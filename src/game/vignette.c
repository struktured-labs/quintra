#pragma bank 21
// Pinned: autobank (255) packed these into nearly-full banks 2/17/19.
// Banks 20+ were empty; one bank keeps the player and its art together.
// Stage-transition vignettes. Data-driven: every picture, text line, effect
// state, palette and timing comes from scripts/gen_vignettes.py output
// (src/render/vignette_*.c). This file is the one generic player.
//
// Timeline (60 fps): black load (~10 frames, art copied with the LCD on
// while every palette is black) -> 4-step fade in over 16 frames -> walk and
// effect -> exit fade to black, or a white lift for the Riftwild. A, B or
// START skips from frame 8. The room returns through room_request_resume(),
// which reloads every BG tile range the vignette borrowed.

#include "render/solmar_art.h"
#include <gb/gb.h>
#include <gb/cgb.h>
#include <string.h>

#include "render/obj_band.h"
#include "audio/jingle.h"
#include "audio/sfx.h"
#include "core/types.h"
#include "game/dialog.h"
#include "game/hero_dir.h"
#include "game/loop.h"
#include "game/player.h"
#include "game/room.h"
#include "game/run_state.h"
#include "game/spawn_reach.h"
#include "game/sram.h"
#include "game/vignette.h"
#include "render/palette.h"
#include "render/tiles.h"
#include "render/vignette_data.h"
#include "render/class_palettes.h"

BANKREF(vignette_enter)

void room_prepare_stage_arrival(u8 stage) BANKED;

static u8 vig_id;
static u8 vig_file;
// WRAM is full (#1018): the picture's metadata and both palette buffers,
// 224 bytes, borrow the spawn flood's queue (SCRATCH_VIGNETTE, spawn_reach.h).
// A vignette plays over a room that is already built, or before the new
// run's first room_enter, and the room never ticks under it, so no flood,
// reward snap, shot sweep or Riftwild build runs while they are live.
// vignette_enter reloads all three before the first frame reads them.
#define vig_meta     (SCRATCH_VIGNETTE)
#define vig_pal      ((u16 *)(SCRATCH_VIGNETTE + VIG_META_SIZE))
#define vig_hero_pal ((u16 *)(SCRATCH_VIGNETTE + VIG_META_SIZE + 64))
// Must end below byte 608, where the pocket rooms' state begins.
typedef char vig_scratch_fits[(364 + VIG_META_SIZE + 64 + 8 <= 608) ? 1 : -1];
static u8 vig_load;      // load step; VIG_LOADED once playing
static u8 vig_t;         // frame since fade-in start
static u8 vig_exit_k;    // exit fade progress (0 = not exiting)
static u8 vig_cyc_phase;
static u8 vig_hero_k;    // hero fade step, 4 = hidden
// 1 when the new-run foyer vignette plays before the first room_enter.
// There is no room yet, so the exit must take the fresh room_enter path
// (procgen, spawn, stage music) rather than the resume path, and the
// champion art and palette must be loaded here (VRAM still holds the
// class select screen).
static u8 vig_fresh;

#define VIG_LOADED 0xFF
#define VIG_ROW_STEPS 3
#define VIG_BLACK BGR555(1, 0, 3)
#define VIG_WHITE BGR555(31, 31, 31)
// Leaves borrow an exclusive-OBJ tile (0x8000-0x87FF). BG 8800 mode does
// not use that range, and room_enter reloads every OBJ tile on resume.
#define VIG_FX_TILE 32
#define VIG_FX_SPR  4
#define VIG_FX_MAX  6
#define VIG_FX_LEAVES 1
#define VIG_FX_SNOW   2
#define VIG_FX_BATS   3
#define VIG_FX_SHARDS 4
#define VIG_LEAF_TILE VIG_FX_TILE
#define VIG_LEAF_SPR  VIG_FX_SPR

u8 room_start_vignette;
u8 vig_from_town;
extern u8 stage_fade;

// 8x8 leaf, colours 1=dark, 2=mid, 3=light rim.
static const u8 vig_leaf_tile[16] = {
    0x18, 0x00,
    0x3C, 0x08,
    0x7E, 0x1C,
    0x7C, 0x38,
    0x3C, 0x18,
    0x18, 0x08,
    0x08, 0x00,
    0x00, 0x00
};

// 8x8 snowflake, colours 1=mid, 2=light, 3=white.
static const u8 vig_snow_tile[16] = {
    0x10, 0x00,
    0x54, 0x10,
    0x38, 0x10,
    0xFE, 0x38,
    0x38, 0x10,
    0x54, 0x10,
    0x10, 0x00,
    0x00, 0x00
};

// 8x8 bat, flapped with X/Y flips.
static const u8 vig_bat_tile[16] = {
    0xC6, 0x00,
    0x6C, 0x44,
    0x38, 0x28,
    0x10, 0x10,
    0x00, 0x00,
    0x00, 0x00,
    0x00, 0x00,
    0x00, 0x00
};

// 8x8 stone shard that drifts up.
static const u8 vig_shard_tile[16] = {
    0x10, 0x00,
    0x38, 0x10,
    0x7C, 0x38,
    0x7C, 0x28,
    0x38, 0x10,
    0x10, 0x00,
    0x00, 0x00,
    0x00, 0x00
};

static const u8 vig_table[VIG_COUNT] = VIG_TABLE;
static const u8 vig_stage_table[9] = VIG_STAGE_TABLE;
static const u8 vig_zero[16] = { 0 };
// BG slots inside the borrowed ranges that the room resume path leaves
// as-is (measured blank in dungeon, Riftwild and stage-3 rooms): blank them
// again on exit so no vignette art can leak into a later room.
static const u8 vig_blank_slots[] = { 0xC8, 0xC9, 0xCA, 0xCB, 0xFF,
                                      0x44, 0x45, 0x46, 0x47 };

static void vig_io(u8 op, u8 arg, u8 *dst) {
    VIG_DISPATCH(vig_file, op, arg, dst);
}

static u16 meta16(u8 off) {
    return (u16)(vig_meta[off] | ((u16)vig_meta[off + 1] << 8));
}

// k = 0..4 steps from c toward target (4 = target).
static u16 mix(u16 c, u16 target, u8 k) {
    u8 r, g, b;
    u8 inv = (u8)(4 - k);
    r = (u8)(((c & 31) * inv + (target & 31) * k) >> 2);
    g = (u8)((((c >> 5) & 31) * inv + ((target >> 5) & 31) * k) >> 2);
    b = (u8)((((c >> 10) & 31) * inv + ((target >> 10) & 31) * k) >> 2);
    return (u16)(r | ((u16)g << 5) | ((u16)b << 10));
}

static void write_bg_palettes(void) {
    u8 i;
    // loop.c skips its VBlank wait after an overrun frame (the chunked art
    // load can overrun). CRAM ignores writes in mode 3, so only write in VBlank.
    if (LY_REG < 144) wait_vbl_done();
    BCPS_REG = 0x80;
    for (i = 0; i < 32; ++i) {
        BCPD_REG = (u8)vig_pal[i];
        BCPD_REG = (u8)(vig_pal[i] >> 8);
    }
    OCPS_REG = 0x88;     // OBJ palette 1 = the champion
    for (i = 0; i < 4; ++i) {
        OCPD_REG = (u8)vig_hero_pal[i];
        OCPD_REG = (u8)(vig_hero_pal[i] >> 8);
    }
}

static void black_palettes(void) {
    u8 i;
    for (i = 0; i < 32; ++i) vig_pal[i] = VIG_BLACK;
    for (i = 0; i < 4; ++i) vig_hero_pal[i] = VIG_BLACK;
}

// Rebuild this frame's 32 BG colours: base palette, lava-style colour
// cycle, then the global fade (k toward black, or white when lifting).
static void compose_palettes(u8 k, u8 white) {
    u8 i, n, len;
    for (i = 0; i < 32; ++i)
        vig_pal[i] = meta16((u8)(VM_PAL + (i << 1)));
    n = vig_meta[VM_CYC_SLOTS];
    len = vig_meta[VM_CYC_LEN];
    for (i = 0; i < n; ++i) {
        u8 s = vig_meta[(u8)(VM_CYC + (i << 1))];
        u8 c = (u8)(vig_meta[(u8)(VM_CYC + (i << 1) + 1)] + vig_cyc_phase);
        while (c >= len) c = (u8)(c - len);
        vig_pal[s] = meta16((u8)(VM_CYC_COL + (c << 1)));
    }
    if (vig_meta[VM_PULSE_MASK] | vig_meta[VM_PULSE_MASK + 1]
        | vig_meta[VM_PULSE_MASK + 2] | vig_meta[VM_PULSE_MASK + 3]) {
        u8 per = vig_meta[VM_PULSE_PERIOD];
        u8 ph, half, pk;
        if (!per) per = 16;
        ph = (u8)(vig_t % per);
        half = (u8)(per >> 1);
        if (!half) half = 1;
        pk = (u8)(ph < half
            ? (u16)ph * 3u / half
            : (u16)(per - 1u - ph) * 3u / half);
        if (pk > 3) pk = 3;
        if (pk) {
            for (i = 0; i < 32; ++i) {
                u8 bit = vig_meta[(u8)(VM_PULSE_MASK + (i >> 3))];
                if (bit & (u8)(1 << (i & 7)))
                    vig_pal[i] = mix(vig_pal[i], VIG_WHITE, pk);
            }
        }
    }
    if (k) {
        u16 target = white ? VIG_WHITE : VIG_BLACK;
        for (i = 0; i < 32; ++i) vig_pal[i] = mix(vig_pal[i], target, k);
    }
    for (i = 0; i < 4; ++i) {
        u16 c = vig_hero_k >= 4 ? VIG_BLACK
            : mix(palette_obj1_shadow[i], VIG_BLACK, vig_hero_k);
        vig_hero_pal[i] = k ? mix(c, white ? VIG_WHITE : VIG_BLACK, k) : c;
    }
}

static void hide_hero(void) {
    u8 i;
    for (i = 0; i < 4; ++i) move_sprite(i, 0, 0);
}

static void hide_fx(void) {
    u8 i;
    for (i = 0; i < VIG_FX_MAX; ++i) move_sprite((u8)(VIG_FX_SPR + i), 0, 0);
}

static void hide_leaves(void) {
    hide_fx();
}

static void load_fx_obj(void) {
    static const u16 leaf_pal[4] = {
        VIG_BLACK, BGR555(8, 14, 3), BGR555(16, 22, 4), BGR555(22, 26, 8)
    };
    static const u16 snow_pal[4] = {
        VIG_BLACK, BGR555(16, 22, 28), BGR555(22, 26, 31), BGR555(31, 31, 31)
    };
    static const u16 bat_pal[4] = {
        VIG_BLACK, BGR555(8, 2, 10), BGR555(14, 4, 16), BGR555(22, 8, 18)
    };
    static const u16 shard_pal[4] = {
        VIG_BLACK, BGR555(10, 4, 16), BGR555(18, 8, 24), BGR555(24, 16, 28)
    };
    const u16 *pal = leaf_pal;
    const u8 *tile = vig_leaf_tile;
    u8 fx = vig_meta[VM_FX];
    u8 i;
    if (fx == VIG_FX_SNOW) { tile = vig_snow_tile; pal = snow_pal; }
    else if (fx == VIG_FX_BATS) { tile = vig_bat_tile; pal = bat_pal; }
    else if (fx == VIG_FX_SHARDS) { tile = vig_shard_tile; pal = shard_pal; }
    set_sprite_data(VIG_FX_TILE, 1, tile);
    if (LY_REG < 144) wait_vbl_done();
    OCPS_REG = 0x90;     // OBJ palette 2
    for (i = 0; i < 4; ++i) {
        OCPD_REG = (u8)pal[i];
        OCPD_REG = (u8)(pal[i] >> 8);
    }
    hide_fx();
}

static void place_leaves(void) {
    static const u8 lx[4] = { 36, 56, 104, 124 };
    static const u8 lphase[4] = { 0, 37, 74, 111 };
    static const u8 lspd[4] = { 1, 2, 1, 2 };
    u8 i;
    if (vig_meta[VM_FX] != VIG_FX_LEAVES) return;
    for (i = 0; i < 4; ++i) {
        u8 t = (u8)(vig_t + lphase[i]);
        u8 y = (u8)(12 + (u8)((u16)t * lspd[i] % 100));   /* 12..111 */
        u8 x = (u8)(lx[i] + ((t >> 3) & 2) - 1);
        u8 spr = (u8)(VIG_LEAF_SPR + i);
        set_sprite_tile(spr, VIG_LEAF_TILE);
        set_sprite_prop(spr, (u8)(0x02
            | ((t >> 4) & 1 ? S_FLIPX : 0)
            | ((t >> 5) & 1 ? S_FLIPY : 0)));
        move_sprite(spr, (u8)(x + 8), (u8)(y + 16));
    }
}

static void place_fx(void) {
    u8 fx = vig_meta[VM_FX];
    u8 i, n, spr, x, y, t, prop;
    static const u8 snow_x[6] = { 32, 48, 64, 88, 108, 128 };
    static const u8 snow_ph[6] = { 0, 21, 47, 70, 96, 118 };
    static const u8 snow_sp[6] = { 1, 2, 1, 1, 2, 1 };
    static const u8 bat_x[3] = { 28, 48, 64 };
    static const u8 bat_y[3] = { 22, 30, 18 };
    static const u8 bat_ph[3] = { 0, 40, 80 };
    static const u8 shard_x[4] = { 20, 44, 100, 124 };
    static const u8 shard_ph[4] = { 0, 28, 52, 84 };
    if (fx == VIG_FX_NONE) return;
    if (fx == VIG_FX_LEAVES) { place_leaves(); return; }
    n = (u8)(fx == VIG_FX_SNOW ? 6 : fx == VIG_FX_BATS ? 3 : 4);
    for (i = 0; i < VIG_FX_MAX; ++i) {
        spr = (u8)(VIG_FX_SPR + i);
        if (i >= n) { move_sprite(spr, 0, 0); continue; }
        t = (u8)(vig_t + (fx == VIG_FX_SNOW ? snow_ph[i]
                          : fx == VIG_FX_BATS ? bat_ph[i] : shard_ph[i]));
        if (fx == VIG_FX_SNOW) {
            y = (u8)(8 + (u8)((u16)t * snow_sp[i] % 100));   /* 8..107 */
            x = (u8)(snow_x[i] + ((t >> 4) & 3) - 1);
            prop = (u8)(0x02 | ((t >> 5) & 1 ? S_FLIPX : 0));
        } else if (fx == VIG_FX_BATS) {
            x = (u8)(bat_x[i] + (u8)((t >> 1) & 31) - 8);
            y = (u8)(bat_y[i] + ((t >> 3) & 4));
            prop = (u8)(0x02
                | ((t >> 4) & 1 ? S_FLIPX : 0)
                | ((t >> 3) & 1 ? S_FLIPY : 0));
            if (y >= 108 || y < 8) { move_sprite(spr, 0, 0); continue; }
        } else {
            y = (u8)(104 - (u8)((u16)t % 96));   /* 9..104 */
            x = (u8)(shard_x[i] + ((t >> 3) & 2) - 1);
            prop = (u8)(0x02 | ((t >> 4) & 1 ? S_FLIPX : 0));
        }
        set_sprite_tile(spr, VIG_FX_TILE);
        set_sprite_prop(spr, prop);
        move_sprite(spr, (u8)(x + 8), (u8)(y + 16));
    }
}

static void place_hero(void) {
    u8 t0 = vig_meta[VM_WALK_T0];
    u8 t1 = vig_meta[VM_WALK_T1];
    u8 y0 = vig_meta[VM_HERO_Y0];
    u8 y1 = vig_meta[VM_HERO_Y1];
    u8 x = vig_meta[VM_HERO_X];
    u8 y, base, facing;
    u8 moving = vig_t > t0 && vig_t < t1;
    // Walk cycle: alternate the idle pose and the authored stride beat
    // every 8 frames while walking, as the room does.
    u8 band = (u8)((moving && ((vig_t >> 3) & 1))
        ? SPR_CLASS_WALK_A_BASE : SPR_CLASS_BASE);
    if (vig_hero_k >= 4) { hide_hero(); return; }
    // Dungeon entry (#568): the hero looks at the camera, then turns and
    // walks into the entrance with its back to us, and stays facing the
    // door. hero_pose() picks the view from player.facing, so borrow it.
    facing = player.facing;
    player.facing = (vig_t <= t0) ? FACE_S : (y1 < y0 ? FACE_N : FACE_S);
    base = HERO_POSE_TILE(hero_pose(band));
    player.facing = facing;
    if (vig_t <= t0) y = y0;
    else if (vig_t >= t1) y = y1;
    else {
        // smoothstep(p) with p in 0..255
        u16 p = (u16)(((u16)(vig_t - t0) << 8) / (u8)(t1 - t0));
        u32 e = ((u32)p * p * (768u - 2u * p)) >> 16;
        y = (u8)(y0 - (u8)(((u16)(y0 - y1) * (u16)e) >> 8));
    }
    set_sprite_tile(0, (u8)(base + 0));
    set_sprite_tile(1, (u8)(base + 1));
    set_sprite_tile(2, (u8)(base + 2));
    set_sprite_tile(3, (u8)(base + 3));
    set_sprite_prop(0, 0x01); set_sprite_prop(1, 0x01);
    set_sprite_prop(2, 0x01); set_sprite_prop(3, 0x01);
    move_sprite(0, (u8)(x + 8), (u8)(y + 16));
    move_sprite(1, (u8)(x + 16), (u8)(y + 16));
    move_sprite(2, (u8)(x + 8), (u8)(y + 24));
    move_sprite(3, (u8)(x + 16), (u8)(y + 24));
}

static void apply_events(void) {
    u8 i, n = vig_meta[VM_EVENTS];
    for (i = 0; i < n; ++i) {
        if (vig_meta[(u8)(VM_EV + (i << 1))] == vig_t)
            vig_io(VIG_OP_STATE, vig_meta[(u8)(VM_EV + (i << 1) + 1)], 0);
    }
}

// vignette_enter/vignette_tick are reached only through the screens[] table
// in loop.c, which switches to BANK(vignette_enter) before the call.
void vignette_enter(void) {
    u8 i;
    u8 entry = vig_table[vig_id];
    vig_file = (u8)(entry >> 4);
    vig_io(VIG_OP_META, (u8)(entry & 0x0F), vig_meta);
    // Room entry already started the stage track; a dungeon picture's ditty
    // goes first and the track then plays once from its top (#2095). The
    // foyer has no room yet: its track starts after the picture.
    if (vig_meta[VM_SFX] && vig_id > VIG_RIFT_HOLLOW && !vig_fresh)
        jingle_arm();
    // The door path may have queued room palette heals; they must not
    // repaint the vignette mid-play.
    palette_bg_pending_commit = 0;
    palette_bg_dirty = 0;
    palette_obj_pending_commit = 0;
    HIDE_WIN;
    SCX_REG = 0;
    SCY_REG = 0;
    VBK_REG = 0;
    for (i = 0; i < 40; ++i) move_sprite(i, 0, 0);
    wait_vbl_done();
    // No room has loaded yet on the new-run foyer: palette 1 is still class
    // select's. Load the champion's colours in this VBlank.
    if (vig_fresh) class_palette_load_obj(1, player.class_id);
    // The champion fades from palette_obj1_shadow, the WRAM copy of OBJ 1.
    // It used to read OCPD back here, which WasmBoy (the itch web player)
    // does not support: all four colours came back equal and the hero
    // walked in as a flat silhouette (#424).
    black_palettes();
    write_bg_palettes();
    // Foyer: the champion art is class select's until now. Copy it only once
    // every palette is black (the copy also refreshes 0x8A00+ stride/hurt art
    // that aliases BG tiles); the vignette's own BG art streams in after.
    if (vig_fresh) tiles_load_all_class_sprites();
    // The back and front views the walk-in uses (#568) live in the hero-dir
    // atlas. The room loads it on entry; the new-run foyer has no room yet.
    tiles_load_hero_dir_atlas(player.class_id);
    solmar_art_load();
    SHOW_SPRITES;
    vig_load = 0;
    vig_t = 0;
    vig_exit_k = 0;
    vig_cyc_phase = 0;
    vig_hero_k = 0;
    if (vig_meta[VM_FX]) load_fx_obj();
    else hide_fx();
}

static screen_id_t vignette_finish(void) {
    u8 i;
    hide_hero();
    hide_leaves();
    OBJ_HIDE();
    // Restore the champion's colours outside mode 3.
    palette_obj_load(1, palette_obj1_shadow);
    for (i = 0; i < sizeof(vig_blank_slots); ++i)
        set_bkg_data(vig_blank_slots[i], 1, vig_zero);
    // Presentation time is not run time (same rule as the reward tableau).
    g_vbl_ticks = 0;
    // New-run foyer: no room exists yet, so build it fresh (procgen, spawn
    // position, stage music). Resuming here left the player at (0,0) in an
    // empty, silent room on every new game since #127.
    if (vig_fresh) vig_fresh = 0;
    else room_request_resume();
    // Skipped mid-ditty: the rest of it plays on the room reveal (#1769).
    jingle_carry();
    return SCREEN_ROOM;
}

screen_id_t vignette_tick(u8 keys, u8 pressed) {
    u8 tiles_steps;
    keys;
    // Top of VBlank: commit last frame's colours first. 72 CRAM bytes, well
    // inside mode 1 when the loop dispatches right after wait_vbl_done().
    write_bg_palettes();
    if (vig_load != VIG_LOADED) {
        tiles_steps = (u8)((vig_meta[VM_TILES] + 31) >> 5);
        if (vig_load < tiles_steps) {
            vig_io(VIG_OP_TILES, vig_load, 0);
        } else if (vig_load < (u8)(tiles_steps + VIG_ROW_STEPS)) {
            vig_io(VIG_OP_ROWS, (u8)(vig_load - tiles_steps), 0);
        } else {
            vig_io(VIG_OP_TEXT, vig_meta[VM_VARIANT], 0);
            apply_events();
            vig_load = VIG_LOADED;
            compose_palettes(4, 0);
            return SCREEN_SELF;
        }
        vig_load++;
        return SCREEN_SELF;
    }

    // Voice at frame 8, once the fade-in is half way up (k = 2), not during
    // the black art load, and before the skip check so a skip on this very
    // frame still plays it. Dungeon pictures get the walk-in ditty (#435):
    // 144 frames, over before the exit fade (exit_t >= 160); stage music
    // waits for it. The Riftwild gate keeps its short shimmer.
    if (vig_t == 8 && vig_meta[VM_SFX]) {
        if (vig_id > VIG_RIFT_HOLLOW) jingle_play();
        else sfx_play_reward(SFX_REWARD_MAGIC);
    }
    if (vig_t >= 8 && !vig_exit_k && vig_t < vig_meta[VM_EXIT_T]
        && (pressed & (J_A | J_B | J_START))) {
        vig_t = vig_meta[VM_EXIT_T];
    }
    if (vig_t >= vig_meta[VM_EXIT_T]) {
        // 4 exit steps, 4 frames each (skip and natural end share it).
        u8 k = (u8)(((u8)(vig_t - vig_meta[VM_EXIT_T]) >> 2) + 1);
        if (k > 4) return vignette_finish();
        vig_exit_k = k;
    }
    if (vig_t) apply_events();
    if (vig_meta[VM_CYC_SLOTS]
        && vig_t % vig_meta[VM_CYC_PERIOD] == 0) vig_cyc_phase++;
    if (vig_t >= vig_meta[VM_FADE_T0]) {
        u8 k = (u8)((u8)(vig_t - vig_meta[VM_FADE_T0]) / vig_meta[VM_FADE_STEP]);
        vig_hero_k = k > 4 ? 4 : k;
    }
    place_hero();
    place_fx();
    {
        u8 k = 0, white = 0;
        u8 flash = vig_meta[VM_FLASH_T];
        if (vig_t < 16) k = (u8)(4 - (vig_t >> 2));
        if (flash && vig_t >= flash && vig_t < (u8)(flash + 8)) {
            k = vig_t < (u8)(flash + 4) ? 3 : 2;
            white = 1;
        }
        if (vig_exit_k) {
            k = vig_exit_k;
            white = vig_meta[VM_EXIT_WHITE];
        }
        compose_palettes(k, white);
    }
    vig_t++;
    return SCREEN_SELF;
}

static u8 vig_arm(u8 id) {
    u16 bit;
    if (id >= VIG_COUNT) return 0;
    bit = (u16)1 << id;
    if (run_state.vignette_seen & bit) return 0;
    if (vignette_cutscenes_off()) return 0;
    run_state.vignette_seen |= bit;
    vig_id = id;
    vig_fresh = 0;
    // The seam already saved the suspend; save again so a save-and-quit or
    // power cycle mid-run cannot replay this vignette.
    sram_save_run();
    return 1;
}

static screen_id_t vig_try_stage(u8 stage, u8 use_card) {
    u8 slot = stage;
    while (slot >= 9) slot = (u8)(slot - 9);
    if (vig_arm(vig_stage_table[slot])) return SCREEN_VIGNETTE;
    if (!use_card) return SCREEN_SELF;
    room_prepare_stage_arrival(stage);
    return SCREEN_DIALOG;
}

screen_id_t vignette_arrival(u8 from_world, u8 stage) BANKED {
    u8 from_town = vig_from_town;
    vig_from_town = 0;
    if (!run_state.world_mode) {
        if (RUN_ROOM_IS_TOWN(run_state.room_counter))
            return SCREEN_SELF;
        if (!from_world && !from_town)
            return SCREEN_SELF;
        // Riftwild-to-dungeon falls back to the classic stage card.
        // Town and new-run foyer keep the existing dim fade instead.
        return vig_try_stage(stage, from_world);
    }
    if (!from_world
        && vig_arm(RUN_RIFTWILD_IS_HOLLOW() ? VIG_RIFT_HOLLOW : VIG_RIFT_WAKING))
        return SCREEN_VIGNETTE;
    return SCREEN_SELF;
}

screen_id_t vignette_on_run_start(u8 stage) BANKED {
    // Stay on RUN_INIT across a real frame boundary so a test harness can
    // mark vignettes seen after run_state_init clears the bits and before
    // this arms. A bare SELF tick is not enough: when the (fast) init pass
    // ends just before VBlank, the loop's overrun rule skips its own wait
    // and this tick and the arm ran inside one video frame.
    static u8 delay;
    room_start_vignette = 0;
    if (!delay) {
        delay = 1;
        wait_vbl_done();
        return SCREEN_SELF;
    }
    delay = 0;
    if (run_state.world_mode || RUN_ROOM_IS_TOWN(run_state.room_counter))
        return SCREEN_ROOM;
    {
        screen_id_t next = vig_try_stage(stage, 0);
        if (next == SCREEN_VIGNETTE) {
            stage_fade = 0;
            vig_fresh = 1;
            return SCREEN_VIGNETTE;
        }
        return SCREEN_ROOM;
    }
}

screen_id_t vignette_after_shift(void) BANKED {
    if (RUN_RIFTWILD_IS_HOLLOW() && vig_arm(VIG_RIFT_HOLLOW))
        return SCREEN_VIGNETTE;
    return SCREEN_SELF;
}

u8 vignette_cutscenes_off(void) BANKED {
    return (sram_meta_flags() & META_FLAG_CUTSCENES_OFF) ? 1 : 0;
}

void vignette_toggle_cutscenes(void) BANKED {
    sram_meta_set_flag(META_FLAG_CUTSCENES_OFF, !vignette_cutscenes_off());
}

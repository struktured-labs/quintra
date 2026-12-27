#pragma bank 42   /* pinned: banks 1-31 are full (CLAUDE.md) */
// Huge Golem (#1306): the stage-6 Colossus as a temple statue. The torso is
// bank-1 BG tiles fixed in the arena; two 16x16 sprite fists slam and sweep.
// Spec: docs/superpowers/specs/2026-12-15-huge-golem.md
//
// The core entity owns HP, the bar, phases, the volley and Sunfall. It sits
// on the statue's sun-heart and never moves. large_boss_index points at it,
// so combat (torso shot box), large_boss.c (fist draw and contact) and
// room_collision (the hero cannot walk into the torso) find it there.
#include <gb/gb.h>
#include <gb/cgb.h>

#include "audio/sfx.h"
#include "core/types.h"
#include "game/boss_touch.h"
#include "game/briar_crown.h"
#include "game/boss_phase.h"
#include "game/boss_flash.h"
#include "game/entity.h"
#include "game/enemy_ai.h"
#include "game/golem_fuse.h"
#include "generated/enemies.h"
#include "game/boss_wreck.h"
#include "game/golem_huge.h"
#include "game/harkstone.h"
#include "game/frost_wyrm.h"
#include "game/bogheart.h"
#include "game/hydra_huge.h"
#include "game/player.h"
#include "game/room.h"
#include "game/run_state.h"
#include "game/duskharrow.h"
#include "game/sun_golem.h"
#include "render/palette.h"
#include "render/tiles.h"
#include "generated/stages.h"

#define GH_FIST_TILE 40          // bank-0 OBJ: freed SPR_BOSS_BIG cells
#define GH_RISE      24          // px a tracking fist hangs above its mark
#define GH_REST_GAP  4           // px between a resting fist and the torso

// #1583: the walk's offset (px) from the plinth.
#define WALK_PX ((i16)(i8)gh_walk * 8)

// #1742: fists 2 and 3 live in the Sun Golem's overlay (golem_fuse.h).
static u8 *fist_at(u8 i) {
    u8 *f = i < 2 ? SCRATCH_GOLEM : sun_state + SS_FIST2;
    return (i & 1) ? f + GH_FIST_BYTES : f;
}
static u8 fists(void) { return sg_live ? sg_fists : 2; }

// Rest marks: beside the torso, one each side, wherever it stands. With more
// than two fists they stack in two rows clear of the hero's lane and the
// idols' rows, so no line holds more than 10 OBJ (#1742).
#define GH_REST_Y ((u8)(GH_PX_Y + GH_PX_H - 20))
#define GH_REST_Y_LOW  36
#define GH_REST_Y_HIGH 18
static u8 rest_y(u8 i) {
    return fists() <= 2 ? GH_REST_Y : i < 2 ? GH_REST_Y_LOW : GH_REST_Y_HIGH;
}
static u8 rest_x(u8 i) {
    return (i & 1) ? (u8)(GH_PX_X + WALK_PX + GH_PX_W + GH_REST_GAP)
             : (u8)(GH_PX_X + WALK_PX - 16 - GH_REST_GAP);
}

static void put_tile(u8 x, u8 y, u8 t, u8 a) {
    set_bkg_tiles(x, y, 1, 1, &t);
    VBK_REG = 1;
    set_bkg_tiles(x, y, 1, 1, &a);
    VBK_REG = 0;
}

static void load_palettes(u8 bright) {
    u16 body[4], glow[4];
    const u16 *pal = boss_stage_pal[GOLEM_SKIN];
    u8 i;
    // Colour 0 is the arena floor's main shade, so the statue's open pixels
    // read as floor (room.c loads boss_arena_floor_palette into slot 0). It
    // is the live one: a Doom Strike's amber floor (#1583) shows through too.
    body[0] = glow[0] = palette_bg_shadow[BGPAL_FLOOR][2];
    for (i = 1; i < 4; ++i) body[i] = glow[i] = pal[i];
    // The sun-heart and eyes: the light shade swings to near white; a
    // cracked torso's (#1583, Act IV) burn red.
    glow[1] = bright ? 0x2BFF : pal[1];
    glow[3] = bright ? 0x7FFF : pal[3];
    if (gh_cracked) {
        glow[1] = bright ? 0x001F : 0x0010;
        glow[3] = bright ? 0x2D7F : 0x001F;
    }
    palette_bg_load(5, body);
    palette_bg_load(6, glow);
}

// The sun-heart: centred on the torso, a third of the way down.
static void pin_core(entity_t *core) {
    core->x = (ppos_t)(GH_CORE_X + WALK_PX);
    core->y = (ppos_t)GH_CORE_Y;
}

void golem_huge_spawn(entity_t *core) BANKED {
    u8 i;
    pin_core(core);
    for (i = 0; i < 2; ++i) {
        u8 *f = gh_fist(i);
        f[GH_FX] = rest_x(i);
        f[GH_FY] = GH_REST_Y;
        f[GH_FH] = 0;
        f[GH_FS] = GH_REST;
        f[GH_FT] = i ? 150 : 90;        // they alternate
    }
    gh_glow = 0;
    gh_fists_loaded = 0;
    gh_walk = 0;
    gh_cracked = 0;
    sun_spawn(core);
    pin_core(core);
}

// The torso's tile id i (0..63) as an index into gh_torso_tiles.
static u8 torso_data(u8 id) {
    if (id >= 40 && id <= 54) return (u8)(id - 40);
    if (id >= 9 && id <= 20) return (u8)(15 + id - 9);
    return (u8)(27 + id - 55);
}

// #1583: the cracks over the torso, six cells: sunlight breaking through
// the stone, two pixels wide in the light shade. Each is the cell's own tile
// with the crack drawn into it, at bank-1 SG_CRACK_TILE.
static const u8 crack_cell[SG_CRACKS * 2] = { 2, 2, 5, 2, 3, 3, 4, 4, 2, 5, 5, 6 };
static const u8 crack_art[SG_CRACKS][8] = {
    { 0x18, 0x18, 0x30, 0x30, 0x18, 0x0C, 0x0C, 0x06 },
    { 0x0C, 0x18, 0x18, 0x30, 0x30, 0x60, 0x30, 0x18 },
    { 0xC0, 0x60, 0x70, 0x38, 0x0C, 0x0E, 0x06, 0x03 },
    { 0x03, 0x06, 0x0C, 0x1C, 0x18, 0x30, 0x70, 0xC0 },
    { 0x30, 0x30, 0x18, 0x18, 0x0C, 0x0C, 0x06, 0x00 },
    { 0x00, 0x60, 0x30, 0x30, 0x18, 0x1C, 0x0C, 0x18 },
};

static u8 crack_at(u8 x, u8 y) {
    u8 k;
    if (!gh_cracked) return 0xFF;
    for (k = 0; k < SG_CRACKS; ++k)
        if (crack_cell[k << 1] == x && crack_cell[(k << 1) + 1] == y) return k;
    return 0xFF;
}

static void cracks_upload(void) {
    u8 k, r, id, out[16];
    const u8 *src;
    for (k = 0; k < SG_CRACKS; ++k) {
        id = gh_torso_map[crack_cell[(k << 1) + 1] * GH_W + crack_cell[k << 1]];
        if (!id) continue;
        src = gh_torso_tiles + (u16)torso_data(id) * 16;
        for (r = 0; r < 8; ++r) {
            u8 m = crack_art[k][r];
            out[r << 1] = (u8)(src[r << 1] | m);
            out[(r << 1) + 1] = (u8)(src[(r << 1) + 1] | m);
        }
        VBK_REG = 1;
        set_bkg_data((u8)(SG_CRACK_TILE + k), 1, out);
        VBK_REG = 0;
    }
}

// The torso's cells where the walk has it now, cracks included.
static void torso_draw(void) {
    u8 x, y, i, k, x0 = (u8)(GH_X0 + (i8)gh_walk);
    for (y = 0; y < GH_H; ++y)
        for (x = 0; x < GH_W; ++x) {
            i = (u8)(y * GH_W + x);
            if (!gh_torso_map[i]) continue;
            k = crack_at(x, y);
            put_tile((u8)(x0 + x), (u8)(GH_Y0 + y),
                     k == 0xFF ? gh_torso_map[i] : (u8)(SG_CRACK_TILE + k), gh_torso_attr[i]);
        }
}

void golem_huge_crack(void) BANKED {
    gh_cracked = 1;
    cracks_upload();
    torso_draw();
    load_palettes(1);
}

void golem_huge_step(i8 d) BANKED {
    u8 x, y, t, a, left = (u8)(GH_X0 + (i8)gh_walk);
    u8 gone = d > 0 ? left : (u8)(left + GH_W - 1);
    i16 bl, br, bb;
    gh_walk = (u8)((i8)gh_walk + d);
    gh_box_x = (u8)(GH_X0 + (i8)gh_walk);
    // The column it leaves is floor again, and so is every open cell of
    // its old box (the torso's corners are floor, not tiles), then the
    // torso where it stands.
    for (y = 0; y < GH_H; ++y)
        for (x = 0; x < GH_W; ++x) {
            u8 cx = (u8)(left + x), nx = (u8)(cx - gh_box_x);
            // A torso cell of the new box is drawn below.
            if (cx != gone && nx < GH_W && gh_torso_map[y * GH_W + nx]) continue;
            room_floor_cell(cx, (u8)(GH_Y0 + y), &t, &a);
            put_tile(cx, (u8)(GH_Y0 + y), t, a);
        }
    torso_draw();
    // A hero where it lands steps out first: ahead of it, else below it.
    bl = (i16)gh_box_x * 8;
    br = bl + GH_PX_W;
    bb = GH_PX_Y + GH_PX_H;
    if (player.x + 13 >= bl && player.x + 2 < br && player.y + 8 < bb) {
        i16 nx = d > 0 ? br - 2 : bl - 14;
        if (room_player_position_clear(nx, player.y)) player.x = (ppos_t)nx;
        else player.y = (ppos_t)(bb - 8);
    }
    boss_touch_arrived(GOLEM_SKIN);
    // Fists at rest wait beside it wherever it stands.
    for (y = 0; y < fists(); ++y)
        if ((fist_at(y)[GH_FS] & 0x7F) == GH_REST) fist_at(y)[GH_FX] = rest_x(y);
}

// The torso goes straight to VRAM, like the arena's far columns: it is not
// in room_tilemap, so procgen parity and tile behaviour are untouched, and
// the hero is kept out by a box (room_collision.c), not by tile ids.
void golem_huge_stamp(void) BANKED {
    u8 i, t = gh_torso_count;
    const u8 *src = gh_torso_tiles;
    // After the kill the body stays as scenery until the hero leaves, drawn
    // as its wreck (#1443): a redraw in the same arena (the Pack closing)
    // stamps the wreck, never the live body.
    // Outside a boss room these bytes may be the room traps' (spawn_reach.h):
    // lower only a raised flag, so a trap slot's state is never zeroed.
    if (!procgen_current_room_is_boss) {
        if (gh_statue == GH_STATUE_UP) gh_statue = 0;
        return;
    }
    // #1467: Briar Crown's wreck is redrawn the same way.
    briar_wreck_stamp();
    // #1582: Duskharrow's wreck, or its fight's dark, lanterns and pools.
    dusk_stamp();
    // golem_huge_find tags its answer (skin | 0x80): Harkstone is skin 0.
    i = golem_huge_find();
    if (i) {
        gh_statue = GH_STATUE_UP;
        gh_statue_room = run_state.room_counter;
        gh_statue_skin = (u8)(i & 0x7F);
    } else if (gh_statue != GH_STATUE_UP
               || gh_statue_room != run_state.room_counter) {
        gh_statue = 0;
        return;
    }
    if (!i && (gh_statue_skin == GOLEM_SKIN || gh_statue_skin == HYDRA_SKIN)) {
        // The same arena after the kill: the box is the one the live stamp
        // recorded; the room draw has just laid the floor under it. Other
        // skins that borrow the statue flag draw their own aftermath.
        // boss_wreck_stamp clears the step: a redraw ends a collapse.
        boss_wreck_stamp(0);
        return;
    }
    if (gh_statue_skin == HYDRA_SKIN) { hydra_huge_stamp(); return; }
    if (gh_statue_skin == HARK_SKIN) { harkstone_stamp(); return; }
    if (gh_statue_skin == WYRM_SKIN) { wyrm_stamp(); return; }
    if (gh_statue_skin == BOG_SKIN) { bog_stamp(); return; }
    gh_box_x = (u8)(GH_X0 + (i8)gh_walk);
    gh_box_y = GH_Y0;
    gh_box_w = GH_W;
    gh_box_h = GH_H;
    // Upload in id order: 40..54, 9..20, 55..63 (gen_golem_huge_art.py).
    VBK_REG = 1;
    set_bkg_data(40, t < 15 ? t : 15, src);
    if (t > 15) {
        src += 15 * 16;
        t -= 15;
        set_bkg_data(9, t < 12 ? t : 12, src);
        if (t > 12) set_bkg_data(55, (u8)(t - 12), src + 12 * 16);
    }
    VBK_REG = 0;
    load_palettes(0);
    if (gh_cracked) cracks_upload();
    torso_draw();
    // #1583: the temple around it (pillars, grid, an omen's shadows).
    sun_stamp();
}

u8 golem_huge_find(void) BANKED {
    u8 i;
    entity_t *e = entities;
    for (i = 0; i < MAX_ENTITIES; ++i, ++e)
        if (e->type == ENT_ENEMY && (e->flags & EF_ACTIVE)
            && e->ai_data[0] == ENEMY_STONE_SENTINEL && (e->ai_data[3] & 1)
            && HUGE_BG_SKIN(e->ai_data[2]))
            return (u8)(e->ai_data[2] | 0x80);
    return 0;
}


// Step v toward target by at most s.
static u8 toward(u8 v, u8 target, u8 s) {
    if (v < target) return (u8)(target - v <= s ? target : v + s);
    if (v > target) return (u8)(v - target <= s ? target : v - s);
    return v;
}

static u8 clamp_x(i16 v) {
    if (v < 8) return 8;
    if (v > (i16)room_world_width - 24) return (u8)(room_world_width - 24);
    return (u8)v;
}

// Where a sweep starts: its side of the screen, not of the arena, which is
// wider: a fist holding still off screen would warn nobody.
static u8 sweep_edge(u8 i) {
    return clamp_x((i16)room_camera_x + ((i & 1) ? 140 : 4));
}

static u8 clamp_y(i16 v) {
    i16 top = GH_PX_Y + GH_PX_H - 8;
    if (v < top) return (u8)top;
    if (v > (i16)room_world_height - 24) return (u8)(room_world_height - 24);
    return (u8)v;
}

// The fists off their marks and still dangerous.
static u8 attackers(void) {
    u8 i, s, n = 0;
    for (i = 0; i < fists(); ++i) {
        s = fist_at(i)[GH_FS] & 0x7F;
        if (s != GH_REST && s != GH_RETURN) ++n;
    }
    return n;
}

// One sweep at a time (#1874): two fists on the hero's row take the sprites
// the bullets there need, and leave no side to dodge to.
static u8 sweeping(void) {
    u8 i;
    for (i = 0; i < fists(); ++i)
        if ((fist_at(i)[GH_FS] & 0x7F) == GH_SWEEP) return 1;
    return 0;
}

static u8 rest_ticks(void) {
    if (fists() == 3) return SG_FIST_REST_3;
    if (fists() == 4) return boss_act >= 3 ? SG_FIST_REST_4IV : SG_FIST_REST_4;
    return boss_act >= 3 ? SG_FIST_REST_IV : boss_act >= 1 ? SG_FIST_REST_MID : SG_FIST_REST;
}

static void fist_tick(u8 i, u8 busy) {
    u8 *f = fist_at(i);
    u8 next_sweep = (u8)(f[GH_FS] & 0x80);    // slams and sweeps take turns
    switch (f[GH_FS] & 0x7F) {
    case GH_REST:
        // A slow bob while it waits.
        f[GH_FH] = (u8)((gh_glow >> 4) & 1);
        f[GH_FY] = toward(f[GH_FY], rest_y(i), 1);   // the row an act moved
        if (f[GH_FT] > 1) { --f[GH_FT]; return; }
        if (busy || attackers() >= SG_FIST_ATTACKERS) return;
        // #1583: sweeps from Act II (the four acts' boss_act).
        if (boss_act >= 1 && next_sweep) {
            if (sweeping()) return;
            // Sweep: drop at the screen's edge on the hero's row, tremble
            // there (the tell, #1874), then slide.
            f[GH_FS] = (u8)(GH_SWEEP | next_sweep);
            f[GH_FX] = sweep_edge(i);
            f[GH_FY] = clamp_y(player.y);
            f[GH_FT] = RUN_IS_EASY() ? SG_SWEEP_TELL_EASY : SG_SWEEP_TELL;
            room_shake(1, 6);
            sfx_play(SFX_ROAR);
        } else {
            f[GH_FS] = (u8)(GH_TRACK | next_sweep);
            f[GH_FH] = GH_RISE;
            f[GH_FT] = (u8)(SG_FIST_TELL + (boss_act >= 3 ? 18 : boss_act >= 1 ? 28 : 36));
            sfx_play(SFX_TICK);
        }
        return;
    case GH_TRACK:
        // Hover over the hero; the last SG_FIST_TELL frames hold still (the
        // tell). #1583: 24, was 12: a hero at 1 px a frame needs about 12 to
        // leave the fist's box, so 12 frames was no tell at all.
        if (f[GH_FT] > SG_FIST_TELL) {
            f[GH_FX] = toward(f[GH_FX], clamp_x(player.x), 3);
            f[GH_FY] = toward(f[GH_FY], clamp_y(player.y), 3);
        }
        if (--f[GH_FT]) return;
        f[GH_FS] = (u8)(GH_DROP | next_sweep);
        return;
    case GH_DROP:
        if (f[GH_FH] > 6) { f[GH_FH] -= 6; return; }
        f[GH_FH] = 0;
        f[GH_FS] = (u8)(GH_LANDED | next_sweep);
        f[GH_FT] = GH_LANDED_TICKS;
        room_shake(2, 10);
        sfx_play(SFX_HIT);
        return;
    case GH_LANDED:
        if (--f[GH_FT]) return;
        f[GH_FS] = (u8)(GH_RETURN | next_sweep);
        f[GH_FH] = 6;
        return;
    case GH_RETURN: {
        u8 rx = rest_x(i), ry = rest_y(i);
        // 4 px, was 2 (#1874): a volley waits for the fists, and the sweep's
        // tell would thin the bullets out.
        f[GH_FX] = toward(f[GH_FX], rx, 4);
        f[GH_FY] = toward(f[GH_FY], ry, 4);
        if (f[GH_FX] != rx || f[GH_FY] != ry) return;
        f[GH_FS] = (u8)(GH_REST | (next_sweep ^ 0x80));
        f[GH_FH] = 0;
        f[GH_FT] = rest_ticks();
        return;
    }
    case GH_SWEEP: {
        u8 end = (i & 1) ? 8 : (u8)(room_world_width - 24);
        if (f[GH_FT]) {
            f[GH_FH] = (u8)((--f[GH_FT] >> 1) & 1);      // ends on 0
            f[GH_FX] = sweep_edge(i);        // in sight if the camera moves
            return;
        }
        f[GH_FX] = toward(f[GH_FX], end, 3);
        if (f[GH_FX] == end) { f[GH_FS] = (u8)(GH_RETURN | next_sweep); f[GH_FH] = 6; }
        return;
    }
    }
}

void golem_huge_tick(entity_t *core, u8 busy) BANKED {
    u8 i;
    // Hits, spells and bombs knock bodies back through several paths; the
    // statue's heart goes straight back (volleys and Sunfall start here).
    pin_core(core);
    // Stage art lands after the room draw on a stage change (room.c), and a
    // stage identity reload puts the 32x32 Golem back at OBJ 40, so the fist
    // tiles go up on the first tick and again every 64 ticks.
    if (!gh_fists_loaded || !(gh_glow & 63)) {
        if (sg_fuse >= FU_AIM) golem_fuse_tiles();   // #1742: one giant fist
        else {
            set_sprite_data(GH_FIST_TILE, 8, gh_fist_tiles);
            sun_load_idols();
        }
        gh_fists_loaded = 1;
    }
    // #1583: a Solar Judgment holds the fists over its shadows.
    if (!sg_hold) {
        if (sg_live && sg_call) busy = 1;    // called in for a Judgment or a fusion
        for (i = 0; i < fists(); ++i) fist_tick(i, busy);
    }
    if (!(++gh_glow & 7) && !boss_flash_t) load_palettes((u8)((gh_glow >> 3) & 1));
}

// #1306: a huge Golem fist that hurts on touch: just landed, or sweeping the
// floor. #1874: not on its way down (it hurt heroes standing above the spot it
// lands on), nor while a sweep holds still.
static u8 golem_fist_hurts(const u8 *f) {
    u8 s=f[GH_FS]&0x7F;
    if (s==GH_LANDED) return f[GH_FT]>GH_LANDED_TICKS-GH_HURT_LANDED;
    return s==GH_SWEEP && !f[GH_FT];
}

u8 golem_huge_contact(void) BANKED {
    u8 i;
    const u8 *f;
    if(sg_fuse) return 0;               // golem_fuse.c owns the giant's touch
    for(i=0;i<fists();++i) {
        f=fist_at(i);
        if(!golem_fist_hurts(f)) continue;
        if(player.x+13>f[GH_FX]+2 && player.x+3<f[GH_FX]+14
            && player.y+15>f[GH_FY]-f[GH_FH]+4
            && player.y+9<f[GH_FY]-f[GH_FH]+16) return 1;
    }
    return 0;
}

// 16x16 fists, 4 OBJ each (or the giant, 16), pinned by nothing: oam_cap
// charges them per cell.
u8 golem_huge_draw(u8 oam) BANKED {
    entity_t *e = &entities[large_boss_index];
    u8 i, tile, prop;
    const u8 *f;
    i16 x, y;
    large_boss_oam_base=255;
    // The hit-flash / volley-tell counter counts down in the boss draw, and
    // the tell (enemy_ai.c) re-arms only at 0. The fists keep their colours
    // (the glow is the Golem's tell); only the count is kept here.
    if(e->ai_data[7]) --e->ai_data[7];
    if(sg_fuse>=FU_AIM) return sun_draw(golem_fuse_draw(oam,e->palette));
    for(i=0;i<fists();++i) {
        f=fist_at(i);
        tile=((f[GH_FS]&0x7F)>=GH_DROP && (f[GH_FS]&0x7F)!=GH_RETURN) ? 44:40;
        prop=e->palette;
        x=(i16)f[GH_FX]-room_camera_x+8;
        y=(i16)f[GH_FY]-f[GH_FH]-room_camera_y+16;
        if(x<=-8 || x>=168) {
            hide_sprite(oam); hide_sprite(oam+1); hide_sprite(oam+2); hide_sprite(oam+3);
        } else if(i&1) {         // a right fist: X-flipped, columns swapped
            set_sprite_tile(oam,tile+1);   set_sprite_prop(oam,prop|S_FLIPX);   move_sprite(oam,(u8)x,(u8)y);
            set_sprite_tile(oam+1,tile);   set_sprite_prop(oam+1,prop|S_FLIPX); move_sprite(oam+1,(u8)(x+8),(u8)y);
            set_sprite_tile(oam+2,tile+3); set_sprite_prop(oam+2,prop|S_FLIPX); move_sprite(oam+2,(u8)x,(u8)(y+8));
            set_sprite_tile(oam+3,tile+2); set_sprite_prop(oam+3,prop|S_FLIPX); move_sprite(oam+3,(u8)(x+8),(u8)(y+8));
        } else {
            set_sprite_tile(oam,tile);     set_sprite_prop(oam,prop);   move_sprite(oam,(u8)x,(u8)y);
            set_sprite_tile(oam+1,tile+1); set_sprite_prop(oam+1,prop); move_sprite(oam+1,(u8)(x+8),(u8)y);
            set_sprite_tile(oam+2,tile+2); set_sprite_prop(oam+2,prop); move_sprite(oam+2,(u8)x,(u8)(y+8));
            set_sprite_tile(oam+3,tile+3); set_sprite_prop(oam+3,prop); move_sprite(oam+3,(u8)(x+8),(u8)(y+8));
        }
        oam+=4;
    }
    return sun_draw(oam);
}

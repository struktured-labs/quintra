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
#include "game/briar_crown.h"
#include "game/boss_phase.h"
#include "game/entity.h"
#include "game/enemy_ai.h"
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
#include "render/palette.h"
#include "render/tiles.h"
#include "generated/stages.h"

#define GH_FIST_TILE 40          // bank-0 OBJ: freed SPR_BOSS_BIG cells
#define GH_RISE      24          // px a tracking fist hangs above its mark
#define GH_REST_GAP  4           // px between a resting fist and the torso

// Rest marks: low beside the torso, one each side.
#define GH_REST_Y ((u8)(GH_PX_Y + GH_PX_H - 20))
static u8 rest_x(u8 i) {
    return i ? (u8)(GH_PX_X + GH_PX_W + GH_REST_GAP)
             : (u8)(GH_PX_X - 16 - GH_REST_GAP);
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
    // read as floor (room.c loads boss_arena_floor_palette into slot 0).
    body[0] = glow[0] = boss_arena_floor_palette[2];
    for (i = 1; i < 4; ++i) body[i] = glow[i] = pal[i];
    // The sun-heart and eyes: the light shade swings to near white.
    glow[1] = bright ? 0x2BFF : pal[1];
    glow[3] = bright ? 0x7FFF : pal[3];
    palette_bg_load(5, body);
    palette_bg_load(6, glow);
}

// The sun-heart: centred on the torso, a third of the way down.
static void pin_core(entity_t *core) {
    core->x = (ppos_t)GH_CORE_X;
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
}

// The torso goes straight to VRAM, like the arena's far columns: it is not
// in room_tilemap, so procgen parity and tile behaviour are untouched, and
// the hero is kept out by a box (room_collision.c), not by tile ids.
void golem_huge_stamp(void) BANKED {
    u8 x, y, i, t = gh_torso_count;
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
    gh_box_x = GH_X0;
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
    for (y = 0; y < GH_H; ++y)
        for (x = 0; x < GH_W; ++x) {
            i = (u8)(y * GH_W + x);
            if (!gh_torso_map[i]) continue;
            put_tile((u8)(GH_X0 + x), (u8)(GH_Y0 + y), gh_torso_map[i], gh_torso_attr[i]);
        }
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

static u8 clamp_y(i16 v) {
    i16 top = GH_PX_Y + GH_PX_H - 8;
    if (v < top) return (u8)top;
    if (v > (i16)room_world_height - 24) return (u8)(room_world_height - 24);
    return (u8)v;
}

static void fist_tick(u8 i, u8 busy) {
    u8 *f = gh_fist(i);
    u8 next_sweep = (u8)(f[GH_FS] & 0x80);    // slams and sweeps take turns
    switch (f[GH_FS] & 0x7F) {
    case GH_REST:
        // A slow bob while it waits.
        f[GH_FH] = (u8)((gh_glow >> 4) & 1);
        if (f[GH_FT] > 1) { --f[GH_FT]; return; }
        if (busy) return;
        if (boss_phase >= 2 && next_sweep) {
            // Sweep: drop at the arena edge on the hero's row, then slide.
            f[GH_FS] = (u8)(GH_SWEEP | next_sweep);
            f[GH_FX] = i ? (u8)(room_world_width - 24) : 8;
            f[GH_FY] = clamp_y(player.y);
            f[GH_FH] = 0;
            f[GH_FT] = 0;
            room_shake(1, 6);
            sfx_play(SFX_ROAR);
        } else {
            f[GH_FS] = (u8)(GH_TRACK | next_sweep);
            f[GH_FH] = GH_RISE;
            f[GH_FT] = boss_phase >= 2 ? 36 : 48;
            sfx_play(SFX_TICK);
        }
        return;
    case GH_TRACK:
        // Hover over the hero; the last 12 frames hold still (the tell).
        if (f[GH_FT] > 12) {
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
        u8 rx = rest_x(i);
        f[GH_FX] = toward(f[GH_FX], rx, 2);
        f[GH_FY] = toward(f[GH_FY], GH_REST_Y, 2);
        if (f[GH_FX] != rx || f[GH_FY] != GH_REST_Y) return;
        f[GH_FS] = (u8)(GH_REST | (next_sweep ^ 0x80));
        f[GH_FH] = 0;
        f[GH_FT] = boss_phase >= 2 ? 60 : 90;
        return;
    }
    case GH_SWEEP: {
        u8 end = i ? 8 : (u8)(room_world_width - 24);
        f[GH_FX] = toward(f[GH_FX], end, 3);
        if (f[GH_FX] == end) { f[GH_FS] = (u8)(GH_RETURN | next_sweep); f[GH_FH] = 6; }
        return;
    }
    }
}

void golem_huge_tick(entity_t *core, u8 busy) BANKED {
    // Hits, spells and bombs knock bodies back through several paths; the
    // statue's heart goes straight back (volleys and Sunfall start here).
    pin_core(core);
    // Stage art lands after the room draw on a stage change (room.c), and a
    // stage identity reload puts the 32x32 Golem back at OBJ 40, so the fist
    // tiles go up on the first tick and again every 64 ticks.
    if (!gh_fists_loaded || !(gh_glow & 63)) {
        set_sprite_data(GH_FIST_TILE, 8, gh_fist_tiles);
        gh_fists_loaded = 1;
    }
    fist_tick(0, busy);
    fist_tick(1, busy);
    if (!(++gh_glow & 7)) load_palettes((u8)((gh_glow >> 3) & 1));
}

// #1306: a huge Golem fist that hurts on touch: dropping onto its mark,
// just landed, or sweeping the floor. A resting or tracking fist is safe.
static u8 golem_fist_hurts(const u8 *f) {
    u8 s=f[GH_FS]&0x7F;
    if (s==GH_DROP) return f[GH_FH]<=12;
    if (s==GH_LANDED) return f[GH_FT]>GH_LANDED_TICKS-GH_HURT_LANDED;
    return s==GH_SWEEP;
}

u8 golem_huge_contact(void) BANKED {
    u8 i;
    const u8 *f;
    for(i=0;i<2;++i) {
        f=gh_fist(i);
        if(!golem_fist_hurts(f)) continue;
        if(player.x+13>f[GH_FX]+2 && player.x+3<f[GH_FX]+14
            && player.y+15>f[GH_FY]-f[GH_FH]+4
            && player.y+9<f[GH_FY]-f[GH_FH]+16) return 1;
    }
    return 0;
}

// Two 16x16 fists, 8 OBJ, pinned by nothing: oam_cap charges them per cell.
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
    for(i=0;i<2;++i) {
        f=gh_fist(i);
        tile=((f[GH_FS]&0x7F)>=GH_DROP && (f[GH_FS]&0x7F)!=GH_RETURN) ? 44:40;
        prop=e->palette;
        x=(i16)f[GH_FX]-room_camera_x+8;
        y=(i16)f[GH_FY]-f[GH_FH]-room_camera_y+16;
        if(x<=-8 || x>=168) {
            hide_sprite(oam); hide_sprite(oam+1); hide_sprite(oam+2); hide_sprite(oam+3);
        } else if(i) {           // the right fist: X-flipped, columns swapped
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
    return oam;
}

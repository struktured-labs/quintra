#pragma bank 54   // pinned with its art (render/hexa_ko_art.c): banks 1-31 are full
// Hexa Dragmar's broken heads, and its death beat (#1300; the parts art of
// #1306).
//
// A head shot down (#1818) breaks over a few ticks (hexa_fall_break): its live
// face is floored, its broken art's tiles go into the ids only that face used
// (gen_hexa_ko_art.py), and the art is stamped where it was. It stays so for
// the rest of the fight.
//
// The death beat: the heart flickers and the broken heads drop off the coil
// one at a time, clockwise from the Wolfkin, in chunks. Last the heart itself
// shatters, and the victory card follows. A head still standing at the kill
// (only a test does that) is broken HEXA_FALL_KO frames before it drops.
//
// The debris is one OBJ tile in the wolf brood's slot (no brood is alive
// once the heart is open) drawn in the colours of what broke on OBJ 3 (the
// warm shots', all cleared by the kill).
#include <gb/gb.h>
#include <gb/cgb.h>

#include "core/types.h"
#include "audio/sfx.h"
#include "game/boss_arena.h"
#include "game/boss_doom.h"
#include "game/entity.h"
#include "game/hexa_boss.h"
#include "game/hexa_brood_art.h"
#include "game/hexa_fall.h"
#include "game/hexa_heads.h"
#include "game/room.h"
#include "render/hexa_bg.h"
#include "render/hexa_ko_art.h"
#include "render/hexa_open.h"
#include "render/hexa_sanctum_art.h"
#include "render/palette.h"
#include "render/tiles.h"

u8 hexa_fall_t;

// Clockwise from the top-left: Wolfkin, Corvin, Vespine, Picsean, Sauran.
static const u8 order[HEXA_KO_HEADS] = HEXA_KO_ORDER;
static const u8 limb_x[6] = HEXA31_LIMB_X;
static const u8 limb_y[6] = HEXA31_LIMB_Y;

static const u16 heart_pal[4] = HEXA_KO_HEART_PAL;

static void cell(u8 x, u8 y, u8 tile, u8 attr) {
    u8 mx = ROOM_BG_MAP_X(x), my = ROOM_BG_MAP_Y(y);
    VBK_REG = 0;
    set_bkg_tile_xy(mx, my, tile);
    VBK_REG = 1;
    set_bkg_tile_xy(mx, my, attr);
    VBK_REG = 0;
}

// Head h's live face goes to floor.
static void floor_face(u8 h) {
    u8 i;
    const u8 *c = &hexa_ko_floor[(u16)hexa_ko_floor_ofs[h] << 1];
    for (i = hexa_ko_floor_ofs[h]; i < hexa_ko_floor_ofs[h + 1]; ++i, c += 2)
        cell(c[0], c[1], HEXA_KO_FLOOR_ID, HEXA_KO_FLOOR_ATTR);
}

// Tiles i..i+n-1 of head h's broken art into the ids its face used; 1 once
// there are no more.
static u8 load(u8 h, u8 i, u8 n) {
    u8 end = hexa_ko_tile_ofs[h + 1];
    const u8 *ids;
    for (i += hexa_ko_tile_ofs[h]; n && i < end; --n, ++i) {
        ids = &hexa_ko_ids[(u16)i << 1];
        VBK_REG = ids[1];
        set_bkg_data(ids[0], 1, &hexa_ko_tiles[(u16)i << 4]);
    }
    VBK_REG = 0;
    return i >= end;
}

// Head h's broken art over its CELLS x CELLS box, or, when it pops, the
// idle coil there with the face gone. An id of 0xFF is floor.
static void stamp(u8 h, u8 pop) {
    u8 x, y, ox = hexa_ko_origin[(u8)(h << 1)], oy = hexa_ko_origin[(u8)((u8)(h << 1) + 1)];
    const u8 *m = &(pop ? hexa_ko_pop : hexa_ko_map)[(u16)h * (HEXA_KO_CELLS * HEXA_KO_CELLS * 2)];
    for (y = 0; y < HEXA_KO_CELLS; ++y)
        for (x = 0; x < HEXA_KO_CELLS; ++x, m += 2) {
            if (m[0] == 0xFF) cell((u8)(ox + x), (u8)(oy + y), HEXA_KO_FLOOR_ID, HEXA_KO_FLOOR_ATTR);
            else cell((u8)(ox + x), (u8)(oy + y), m[0], m[1]);
        }
}

#define TILES_A_TICK 6
u8 hexa_fall_break(u8 h, u8 step) BANKED {
    if (step == 1) {
        floor_face(h);
        return 0;
    }
    step -= 2;
    if (!load(h, (u8)(step * TILES_A_TICK), TILES_A_TICK)) return 0;
    stamp(h, 0);
    return 1;
}

void hexa_fall_restamp(u8 h) BANKED {
    floor_face(h);
    (void)load(h, 0, 255);
    stamp(h, 0);
}

u8 hexa_fall_attr(u8 x, u8 y) BANKED {
    u8 h, i, dx, dy;
    const u8 *c;
    for (h = 0; h < HEXA_KO_HEADS; ++h) {
        if (hexa_limb_state[h] != HEXA_LIMB_BROKEN) continue;
        dx = (u8)(x + 1 - hexa_ko_origin[(u8)(h << 1)]);
        dy = (u8)(y + 1 - hexa_ko_origin[(u8)((u8)(h << 1) + 1)]);
        if (dx > HEXA_KO_CELLS + 1 || dy > HEXA_KO_CELLS + 1) continue;
        if (dx && dx <= HEXA_KO_CELLS && dy && dy <= HEXA_KO_CELLS) {
            c = &hexa_ko_map[(u16)h * (HEXA_KO_CELLS * HEXA_KO_CELLS * 2)
                             + (u8)((u8)((u8)(dy - 1) * HEXA_KO_CELLS + dx - 1) << 1)];
            return c[0] == 0xFF ? HEXA_KO_FLOOR_ATTR : c[1];
        }
        // Beside the box: a cell of the face that was floored.
        c = &hexa_ko_floor[(u16)hexa_ko_floor_ofs[h] << 1];
        for (i = hexa_ko_floor_ofs[h]; i < hexa_ko_floor_ofs[h + 1]; ++i, c += 2)
            if (c[0] == x && c[1] == y) return HEXA_KO_FLOOR_ATTR;
    }
    return 0xFF;
}

void hexa_fall_start(void) BANKED {
    u8 h;
    hexa_fall_t = 1;
    boss_doom_cancel_now();          // #1586: a kill in the omen
    // Every cell idle (no pose, no lit coil or floor mark), but for the heads
    // that are out.
    hexa_bg_paint();
    for (h = 0; h < HEXA_KO_HEADS; ++h)
        if (hexa_limb_state[h] == HEXA_LIMB_BROKEN) {
            floor_face(h);
            stamp(h, 0);
        }
    set_sprite_data(DEBRIS_TILE, 1, hexa_ko_debris);
    hexa_bg_core_blink(0);
}


void hexa_fall_tick(void) BANKED {
    u8 t = hexa_fall_t, k, h, d;
    if (!t) return;
    if (t >= HEXA_FALL_END) {
        // Over: let the sanctum go as hexa_boss_draw does at a kill, here
        // because the kill's rewards may have taken the core's slot.
        hexa_fall_t = 0;
        hexa_boss_active = 0;
        palette_bg_lock = 0;
        boss_arena_body_end();
        boss_arena_end();
        return;
    }
    hexa_fall_t = (u8)(t + 1);
    // The dying heart flickers until the last head has dropped, then shatters.
    if (t < HEXA_FALL_DARK) {
        if ((t & 3) == 0) hexa_bg_core_blink((t & 4) ? 1 : 0);
    } else if (t == HEXA_FALL_DARK) {
        hexa_open_shatter();
        palette_obj_load(DEBRIS_PAL, heart_pal);
        fx_spawn(SPR_FX_IMPACT, 3, HEXA31_HEART_X - 4, HEXA31_HEART_Y - 4, 12);
        room_shake(3, 14);
        sfx_play(SFX_DEATH);
    }
    if (t < HEXA_FALL_HEAD0) return;
    for (k = 0; k < HEXA_KO_HEADS; ++k) {
        u8 at = (u8)(HEXA_FALL_HEAD0 + k * HEXA_FALL_GAP);
        if (t < at) break;
        d = (u8)(t - at);
        h = order[k];
        if (hexa_limb_state[h] != HEXA_LIMB_BROKEN && d < HEXA_FALL_KO) {
            if (d) {             // knocked out: its face, tiles, broken art
                if (d < 8 && hexa_fall_break(h, d)) hexa_limb_state[h] = HEXA_LIMB_BROKEN;
                continue;
            }
            fx_spawn(SPR_FX_IMPACT, 1, (i16)limb_x[h] - 4, (i16)limb_y[h] - 4, 12);
            room_shake(1, 6);
            sfx_play(SFX_HIT);
        } else if (d == HEXA_FALL_KO) {   // it drops off in chunks
            stamp(h, 1);
            palette_obj_load(DEBRIS_PAL, &hexa_ko_pal[(u8)(h << 2)]);
            room_shake(2, 10);
            sfx_play(SFX_DEATH);
        }
    }
}

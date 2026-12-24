#pragma bank 55   /* pinned: bank 30 (will_maxfx.c) has little room left */

#include <gb/gb.h>

#include "core/types.h"
#include "game/cinder_big.h"
#include "game/enemy_ai.h"
#include "game/golem_huge.h"
#include "game/procgen.h"
#include "game/room.h"
#include "game/will_corvin.h"
#include "game/will_maxfx.h"
#include "render/palette.h"
#include "render/tiles.h"

extern u8 entity_oam_high;

// This tick's arguments, for blade_pos.
static i16 fx_cx, fx_cy, fx_px, fx_py;

#define CORONA_T_UP   ((u8)(WILL_MAXFX_TILE + 1))
#define CORONA_T_SIDE ((u8)(WILL_MAXFX_TILE + 2))

// Colour 1 is the mid tone and 2 the dark one, as in the weapon palettes.
static const u8 fx_tiles_corvin[64] = {
    0x00, 0x03, 0x06, 0x09, 0x0E, 0x11, 0x1C, 0x22,
    0x38, 0x44, 0x70, 0x80, 0x40, 0xA0, 0x00, 0x80,
    0x01, 0x03, 0x07, 0x0B, 0x0E, 0x17, 0x1C, 0x3A,
    0x38, 0x74, 0x70, 0xE0, 0x40, 0xE0, 0x80, 0x80,
    0x00, 0x3C, 0x3C, 0x42, 0x24, 0x7E, 0x3C, 0x42,
    0x3C, 0xC3, 0x18, 0xA5, 0x18, 0x24, 0x00, 0x66,
    0x00, 0x3C, 0x3C, 0x42, 0x3C, 0x7E, 0x3C, 0x42,
    0x3C, 0x42, 0x18, 0xC3, 0x18, 0x24, 0x00, 0x24,
};
// The Feather Shuriken's own colours (class_palettes.c), so the cast changes
// nothing on OBJ 2 while he holds it: boss shots, a Wyrm's icicle marks and
// Briar Crown's warning wear that slot too (#1736). It is loaded for a run
// that holds another weapon (#167).
static const u16 pal_corvin[4] = {
    BGR555(0, 0, 0), BGR555(22, 14, 31), BGR555(9, 4, 17), BGR555(31, 29, 31),
};
static const u8 fx_blank[32] = { 0 };

void will_corvin_load(void) BANKED {
    set_sprite_data(WILL_MAXFX_TILE, 4, fx_tiles_corvin);
    palette_obj_load(2, pal_corvin);
}

void will_corvin_hide_effigy(void) BANKED {
    set_sprite_data((u8)(WILL_MAXFX_TILE + 2), 2, fx_blank);
}

// ---- feather paths ----------------------------------------------------------
i16 corvin_x[4], corvin_y[4];
u8 corvin_prop[4];

static const i8 diag_x[4] = { 1, 1, -1, -1 };
static const i8 diag_y[4] = { 1, -1, 1, -1 };
// tile 200 is a "/" feather pointing up-right; mirror it outward per blade.
static const u8 diag_prop[4] = { S_FLIPY, 0, S_FLIPX | S_FLIPY, S_FLIPX };

static void blade_pos(u8 k, u8 t, i16 *x, i16 *y) {
    u8 r = (u8)((t > 20 ? 20 : t) * 3);
    i16 o = (i16)((r * 11) >> 4);     // r * 0.7 on the diagonal
    i16 hx = (i16)(fx_cx + diag_x[k] * o);
    i16 hy = (i16)(fx_cy + diag_y[k] * o);
    if (t > 28) {
        u8 s = (u8)(t > 40 ? 12 : t - 28);
        hx = (i16)(hx + (i16)((fx_px - hx) * (i16)s) / 12);
        hy = (i16)(hy + (i16)((fx_py - hy) * (i16)s) / 12);
    }
    if (t >= 40) {
        // The four feathers lock into a white X-crest over the target.
        hx = (i16)(fx_px + diag_x[k] * 5);
        hy = (i16)(fx_py + diag_y[k] * 5);
    }
    *x = hx;
    *y = hy;
}

void will_corvin_blades(u8 t, i16 cx, i16 cy, i16 px, i16 py) BANKED {
    u8 k;
    fx_cx = cx; fx_cy = cy; fx_px = px; fx_py = py;
    for (k = 0; k < 4; ++k) {
        blade_pos(k, t, &corvin_x[k], &corvin_y[k]);
        corvin_prop[k] = diag_prop[k];
    }
}

// With no snap to bring them back, the full art's diagonal burst would pass
// both sides of a body straight ahead, so L1 and L2 fan forward, 60 px out:
// L1 a close pair (40 px until #1736, short of a Colossus from where an
// ordinary A hits it), L2 a wider pair as well.
void will_corvin_fan(u8 level, u8 t, i8 dx, i8 dy, i16 cx, i16 cy) BANKED {
    u8 k, r = (u8)(t > 20 ? 20 : t);
    (void)level;
    r = (u8)(r + (r << 1));
    for (k = 0; k < 4; ++k) {
        u8 f = r, off = (u8)(k < 2 ? 3 + (r >> 3) : 4 + (r >> 1));
        // The side step, a quarter turn from the aim.
        i8 qx = (k & 1) ? dy : (i8)-dy, qy = (k & 1) ? (i8)-dx : dx;
        if (dx && dy) {        // 0.7 on the diagonal
            f = (u8)(((u16)f * 11) >> 4);
            off = (u8)(((u16)off * 11) >> 4);
        }
        corvin_x[k] = (i16)(cx + dx * (i8)f + qx * (i8)off);
        corvin_y[k] = (i16)(cy + dy * (i8)f + qy * (i8)off);
        corvin_prop[k] = (u8)(((i8)(dx + qx) < 0 ? S_FLIPX : 0)
            | ((i8)(dy + qy) > 0 ? S_FLIPY : 0));
    }
}

// ---- tile bodies under a wash ------------------------------------------------
// A BG-tile Colossus carries the floor's colour as its own colour 0 (BG 5 and
// 6), copied every few ticks: under a wash it stood in a box of the old floor
// (#1736). Move that colour with the floor. `old` is the floor before.
void will_wash_bodies(const u16 *old) BANKED {
    u8 slot, k;
    u16 c[4];
    if (!procgen_current_room_is_boss || gh_statue != GH_STATUE_UP) return;
    for (slot = 5; slot < 7; ++slot) {
        for (k = 0; k < 4; ++k) c[k] = palette_bg_shadow[slot][k];
        for (k = 0; k < 4; ++k)
            if (c[0] == old[k]) {
                c[0] = palette_bg_shadow[BGPAL_FLOOR][k];
                palette_bg_load(slot, c);
                break;
            }
    }
}

// ---- the L4 corona ----------------------------------------------------------
// A length of shadow column, which stacks into the pillar, and a thorn, tip
// right. Dark flanks hold the shape on the white flash, the lit core on the
// dimmed room.
static const u8 corona_tiles[32] = {
    0x18, 0x24, 0x18, 0x66, 0x18, 0x66, 0x18, 0x7E,
    0x18, 0x7E, 0x18, 0x66, 0x18, 0x66, 0x18, 0xE7,
    0x00, 0x00, 0x00, 0xE0, 0x00, 0xFC, 0xFC, 0xE3,
    0xFC, 0xE3, 0x00, 0xFC, 0x00, 0xE0, 0x00, 0x00,
};
static const u16 pal_corona[4] = {
    BGR555(0, 0, 0), BGR555(20, 13, 31), BGR555(5, 1, 12), BGR555(31, 31, 31),
};

// Around the 16x16 X-crest, most telling first (a crowded build may light
// only the head of the list): the pillar, its root, then the side rays out
// to the eclipse's 26 px edge.
static const i8 corona_dx[WILL_CORONA_CELS] = { 0, 0, 0, 0, 13, -13, 21, -21 };
static const i8 corona_dy[WILL_CORONA_CELS] = { -13, -21, -29, 13, 0, 0, 0, 0 };

void will_corona_load(void) BANKED {
    set_sprite_data(CORONA_T_UP, 2, corona_tiles);
    palette_obj_load(2, pal_corona);
}

u8 will_corona_draw(i16 x, i16 y, u8 step) BANKED {
    u8 s, k = 0, lo = WILL_CORONA_OAM_HI;
    OAM_item_t *o;
    // The Serpent owns 4..31 and the Cinder Rex 16..39.
    if (serpent_tail_active || (cinder_pack_active && cinder_oam_limit < 40))
        return lo;
    // Blink out over the last ticks.
    if (step >= 6 && (step & 1)) step = 0xFF;
    x = (i16)(x - (i16)room_camera_x + 4);
    y = (i16)(y - (i16)room_camera_y + 12);
    s = entity_oam_high > WILL_CORONA_OAM_LO ? entity_oam_high : WILL_CORONA_OAM_LO;
    for (; s < WILL_CORONA_OAM_HI; ++s) {
        o = &shadow_OAM[s];
        // Above the entity pass's cells, but the specialists' extras and the
        // Sentry eyes draw there too: take only an empty cell or our own.
        // Bank-1 tiles 201 and 202 are a Basilisk's, so the attribute (bank 0,
        // palette 2) has to match as well.
        if (o->y && ((o->prop & 0x0F) != 2
            || (o->tile != CORONA_T_UP && o->tile != CORONA_T_SIDE)))
            continue;
        o->y = 0;
        o->x = 0;
        if (step > 7) continue;
        // One cel per cell; a cel off the screen passes its cell on.
        while (k < WILL_CORONA_CELS) {
            i8 dx = corona_dx[k], dy = corona_dy[k];
            i16 sx = (i16)(x + dx), sy = (i16)(y + dy);
            ++k;
            // The first two ticks show the inner ring only.
            if (step < 2 && (dy < -13 || dx > 13 || dx < -13)) continue;
            if (sx < 1 || sx > 167 || sy < 9 || sy > 147) continue;
            o->y = (u8)sy;
            o->x = (u8)sx;
            o->tile = dx ? CORONA_T_SIDE : CORONA_T_UP;
            o->prop = (u8)(2 | (dx < 0 ? S_FLIPX : 0) | (dy > 0 ? S_FLIPY : 0));
            if (lo == WILL_CORONA_OAM_HI) lo = s;
            break;
        }
    }
    return lo;
}

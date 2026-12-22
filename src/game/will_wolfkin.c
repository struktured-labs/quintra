#pragma bank 55   /* pinned: bank 30 (will_maxfx.c) has little room left */

// Wolfkin's Moonfang Cross-Rend: the art and the beats (#1682). will_maxfx.c
// (bank 30) owns the shared cast state, the hits, the washes and the voices.

#include <gb/gb.h>

#include "core/types.h"
#include "game/cinder_big.h"
#include "game/claw_forms.h"
#include "game/enemy_ai.h"
#include "game/enemy_new_ai.h"
#include "game/late_miniboss.h"
#include "game/oam_cap.h"
#include "game/player.h"
#include "game/room.h"
#include "game/will_maxfx.h"
#include "game/will_wolfkin.h"
#include "game/wolfkin_max.h"
#include "render/palette.h"
#include "render/tiles.h"
#include "content.h"

extern u8 entity_oam_high;

// The live cast, in will_maxfx.c. Declared here and not in a header:
// will_corvin.c keeps statics of the same names.
extern u8 fx_stop, fx_level;
extern i8 fx_dx, fx_dy;
extern i16 fx_cx, fx_cy, fx_px, fx_py;

#define FX_T(n) ((u8)(WILL_MAXFX_TILE + (n)))

static const u8 fx_tiles_wolfkin[64] = {
    0xC0, 0x00, 0x80, 0x60, 0x48, 0x30, 0x24, 0x18,
    0x12, 0x0C, 0x09, 0x06, 0x05, 0x02, 0x03, 0x00,
    0xC0, 0x40, 0xE0, 0xE0, 0x70, 0x78, 0x38, 0x3C,
    0x1C, 0x1E, 0x0E, 0x0F, 0x05, 0x07, 0x03, 0x03,
    0xC0, 0xC0, 0xF0, 0xE0, 0x74, 0x78, 0x7A, 0x3C,
    0x3C, 0x1E, 0x0E, 0x1E, 0x07, 0x0E, 0x07, 0x04,
    0x90, 0x81, 0x02, 0x20, 0x48, 0x08, 0x02, 0x80,
    0x01, 0x11, 0x44, 0x40, 0x80, 0x08, 0x21, 0x20,
};

static const u16 pal_wolfkin[4] = {
    BGR555(0, 0, 0), BGR555(9, 5, 14), BGR555(24, 8, 31), BGR555(31, 23, 31),
};
// #210 slice 3: the Sword Dive's crescent and blade take the Claw Sword
// form's colour (class_palettes.c rows 8-10, reordered dark, mid, bright).
// Fangclaw, and any MAX after a weapon swap, keep the violet above.
static const u16 pal_claw_form[3][4] = {
    { BGR555(0, 0, 0), BGR555(12, 2, 3), BGR555(30, 7, 7), BGR555(31, 24, 22) },
    { BGR555(0, 0, 0), BGR555(12, 12, 9), BGR555(27, 27, 22), BGR555(31, 31, 31) },
    { BGR555(0, 0, 0), BGR555(7, 4, 2), BGR555(19, 11, 5), BGR555(29, 21, 11) },
};
static const u16 *wolfkin_max_pal(void) {
    u8 f = CLAW_FORM();
    if (f && f <= 3 && player_has_claw_sword()) return pal_claw_form[f - 1];
    return pal_wolfkin;
}
static const u16 pal_white[4] = {
    BGR555(0, 0, 0), BGR555(18, 16, 28), BGR555(28, 26, 31), BGR555(31, 31, 31),
};

// Screen-space OAM entry for a sprite centred on world (x, y), as
// will_maxfx.c's put.
static void put_at(u8 *o, i16 x, i16 y, u8 tile, u8 prop) {
    i16 sx = (i16)(x - (i16)room_camera_x + 4);
    i16 sy = (i16)(y - (i16)room_camera_y + 12);
    if (sx < 1 || sx > 167 || sy < 9 || sy > 147) { o[0] = 0; return; }
    o[0] = (u8)sy;
    o[1] = (u8)sx;
    o[2] = tile;
    o[3] = (u8)(prop | 2);
}

#define put(k, x, y, tile, prop) \
    put_at(&will_maxfx_oam[(u8)((k) << 2)], x, y, tile, prop)

// The Sword Dive (wolfkin_max.c) reports its turnaround; the crescent hangs
// there and shears WOLFKIN_SHEAR_DELAY ticks later (never before f24, so the
// Will wave's crescent cels are gone and the art has its own tiles).
#define WOLFKIN_SHEAR_DELAY 6
static u8 wolfkin_shear_t(void) {
    // fx_stop holds turn tick + 1; 0 while the hero is still flying out.
    if (!fx_stop) return 0xFF;
    return (u8)((fx_stop < 19 ? 18 : (u8)(fx_stop - 1)) + WOLFKIN_SHEAR_DELAY);
}

void will_maxfx_wolfkin_turn(i16 x, i16 y) BANKED {
    if (will_maxfx_live != 1 || fx_stop) return;
    if (x < 12) x = 12;
    if (y < 12) y = 12;
    if (x > (i16)room_world_width - 12) x = (i16)room_world_width - 12;
    if (y > (i16)room_world_height - 12) y = (i16)room_world_height - 12;
    fx_px = x;
    fx_py = y;
    fx_stop = (u8)(will_maxfx_t + 1);
}

static u8 wolfkin_over(u8 t) {
    u8 end;
    // L1 and L2 are the flight's wake: a wall can land him sooner.
    if (fx_level < 3)
        return !wolfkin_max_mode || t >= (fx_level == 1
            ? WILL_MAXFX_WOLFKIN_L1 : WILL_MAXFX_WOLFKIN_L2);
    if (t >= WILL_MAXFX_WOLFKIN_TICKS) return 1;
    if (!fx_stop) return 0;
    end = (u8)(wolfkin_shear_t() + 8);
    if (fx_level == 4 && end < WILL_MAXFX_WOLFKIN_L4)
        end = WILL_MAXFX_WOLFKIN_L4;
    return t >= end;
}

u8 will_wolfkin_tick(u8 t) BANKED {
    u8 beat = 0;
    i16 qx = (i16)(-fx_dy * 4), qy = (i16)(fx_dx * 4);
    // L1 and L2 have no beat two: the scars trail him and that is all.
    u8 shear = fx_level > 2 ? wolfkin_shear_t() : 0xFF;
    if (t == 17 && fx_level > 2) {
        // The Will wave's crescent cels are done (14 frames): borrow 200..203.
        set_sprite_data(WILL_MAXFX_TILE, 4, fx_tiles_wolfkin);
        palette_obj_load(2, wolfkin_max_pal());
    }
    if (shear == 0xFF) goto draw;   // still flying out: no beat two yet
    if (t == (u8)(shear - 6)) palette_obj_load(2, pal_white);
    if (t == shear) beat = WILL_WOLFKIN_SHEAR;
    if (t == (u8)(shear + 2)) palette_obj_load(2, wolfkin_max_pal());
    if (t == (u8)(shear + 4)) beat = WILL_WOLFKIN_CLEAR;
draw:
    if (wolfkin_over(t)) beat = WILL_WOLFKIN_OVER;
    if (t <= 16 || shear == 0xFF) {
        // Two claw scars flicker in the dive's wake.
        if (!(t & 1)) {
            i16 hx = (i16)player.x + 8, hy = (i16)player.y + 8;
            put(0, (i16)(hx - fx_dx * 14 + qx), (i16)(hy - fx_dy * 14 + qy),
                SPR_FX_SWING, fx_dx < 0 ? S_FLIPX : 0);
            if (fx_level > 1)
                put(1, (i16)(hx - fx_dx * 28 - qx), (i16)(hy - fx_dy * 28 - qy),
                SPR_FX_SWING, fx_dx < 0 ? S_FLIPX : 0);
        }
    } else if (t < shear) {
        // The crescent hangs at the turnaround, a crossed pair of claws.
        u8 tile = (t >= (u8)(shear - 6)) ? FX_T(1) : WILL_MAXFX_TILE;
        if (t >= (u8)(shear - 6) || (t & 1)) {
            put(0, (i16)(fx_px - 3), fx_py, tile, 0);
            put(1, (i16)(fx_px + 3), fx_py, tile, S_FLIPX);
        }
    } else {
        // The 16x16 X shears closed, then shatters outward and blinks. L4
        // snaps it open to a 32x32 X (cels 12 px out) before it shatters.
        u8 s = (u8)(t - shear);
        u8 tile;
        if (s >= 8) return beat;     // L4's lingering scars only
        tile = (s < 3) ? FX_T(2) : FX_T(3);
        if (s >= 3 && (t & 1)) return beat;
        if (fx_level == 4 && s) s = (u8)(s < 3 ? 8 : s + 5);
        put(0, (i16)(fx_px - 4 - s), (i16)(fx_py - 4 - s), tile, 0);
        put(1, (i16)(fx_px + 4 + s), (i16)(fx_py - 4 - s), tile, S_FLIPX);
        put(2, (i16)(fx_px - 4 - s), (i16)(fx_py + 4 + s), tile, S_FLIPY);
        put(3, (i16)(fx_px + 4 + s), (i16)(fx_py + 4 + s), tile,
            S_FLIPX | S_FLIPY);
    }
    return beat;
}

// L4 (#1682): claw scars linger along the dive lane from the shear on, at
// eighths of its length so none sits on the hero or the X. They take only the
// OBJ cells the entity pass left free below the art's own, and raise
// entity_oam_high over them (as trap_sentry.c's eyes do): the next pass parks
// them and the line cap may hide them. A full table (a crowd, the Serpent)
// just shows fewer. New monsters and late mini-bosses keep extra cells above
// that mark, so their rooms go without.
void will_wolfkin_draw_scars(void) BANKED {
    i16 sx, sy, x = fx_cx, y = fx_cy;
    // 12 px to either side in turn: on the lane itself they share the hero's
    // and the blade's lines, and the cap would hide four of the six.
    i8 q = (fx_dx && fx_dy) ? 9 : 12;
    i8 qx = (i8)(-fx_dy * q), qy = (i8)(fx_dx * q);
    u8 k, oam = entity_oam_high;
    if (!fx_stop || will_maxfx_t <= wolfkin_shear_t()) return;
    if (new_monsters_in_room || late_mb_live || cinder_pack_active
        || oam < 4) return;
    sx = (i16)((fx_px - fx_cx) >> 3);
    sy = (i16)((fx_py - fx_cy) >> 3);
    for (k = 0; k < 6 && oam < WILL_MAXFX_OAM_LO; ++k, ++oam) {
        x += sx;
        y += sy;
        qx = (i8)-qx;
        qy = (i8)-qy;
        put_at((u8 *)&shadow_OAM[oam], (i16)(x + qx), (i16)(y + qy),
            WILL_MAXFX_TILE, (u8)(OAM_CAP_LOW | (fx_dx < 0 ? S_FLIPX : 0)));
    }
    entity_oam_high = oam;
}

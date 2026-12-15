#pragma bank 26

#include <gb/gb.h>
#include "core/types.h"
#include "game/entity.h"
#include "game/room.h"
#include "game/prism_toggle.h"
#include "game/puzzle.h"
#include "game/sun_lattice.h"
#include "render/tiles.h"
#include "game/wolfkin_sword.h"
#include "game/claw_forms.h"
#include "game/player.h"

/* The blade is parented, so projectile_update_one skips traveling wall
 * despawn. Still interact with tiles the hitbox overlaps: a swing that
 * visually covers a crystal, pot, or Helio Vane must affect it. */

/* One swing turns a Helio Vane once. The blade overlaps a vane for many
 * frames (spin 21, stab 10) and the vane's own debounce is 8, so without
 * this a single swing flipped it two or three times. wolfkin_sword_fire
 * clears the list; every vane in reach still turns, each exactly once.
 * Prism Toggle orbs share the list: a 21-frame spin outlasts the orb's
 * 20-frame strike cooldown and would otherwise flip the chamber twice. */
#define SWING_VANES 4
u8 sword_vane_n;
static u8 sword_vane_x[SWING_VANES], sword_vane_y[SWING_VANES];

static void strike_vane_once(u8 tx, u8 ty, u8 orb) {
    u8 i;
    for (i = 0; i < sword_vane_n; ++i)
        if (sword_vane_x[i] == tx && sword_vane_y[i] == ty) return;
    if (sword_vane_n >= SWING_VANES) return;
    if (orb ? !prism_strike(tx, ty) : !sun_lattice_strike(tx, ty)) return;
    sword_vane_x[sword_vane_n] = tx;
    sword_vane_y[sword_vane_n] = ty;
    sword_vane_n++;
}

/* One sample point. sx/sy are i16 world pixels; off-map samples skip. */
static void touch_px(entity_t *e, i16 sx, i16 sy) {
    u8 t, tx, ty;
    if (sx < 0 || sy < 0) return;
    t = room_tile_at_px(sx, sy);
    /* Only these four tiles react below; the blade mostly sweeps floor,
     * so leave before the tile coordinates and the chain (#1166). */
    if (t != BGT_CRYSTAL && t != BGT_POT && t != BGT_WALL_CRACK && t != BGT_PILLAR)
        return;
    tx = (u8)(sx >> 3);
    ty = (u8)(sy >> 3);
    /* A Prism Toggle orb is a crystal tile that room_break_crystal
     * deliberately ignores; every other player strike reaches it
     * through prism_shot_tile, so the blade must strike it too or
     * Wolfkin's A can never flip the chamber (#203). */
    if (t == BGT_CRYSTAL && room_puzzle_kind == PUZZLE_PRISM_TOGGLE
        && PRISM_IS_ORB(tx, ty))
        strike_vane_once(tx, ty, 1);
    else if (t == BGT_CRYSTAL) room_break_crystal(tx, ty);
    else if (t == BGT_POT) room_break_pot(tx, ty);
    // Shardclaw (#210) bites the amber cracked walls it overlaps.
    // Plain walls and cover stay bomb-only. A MAX blade does so only
    // while the Claw Sword is worn (slice 3: the MAX is the champion's).
    else if (t == BGT_WALL_CRACK && CLAW_FORM() == CLAW_SHARD
        && (!(e->ai_data[7] & SWORD_MAX_BLADE) || player_has_claw_sword()))
        room_open_secret(tx, ty);
    else if (t == BGT_PILLAR && room_puzzle_kind == PUZZLE_SUN_LATTICE)
        strike_vane_once(tx, ty, 0);
}

/* #1166: the byte-grid path. touch_px acts only on the four tiles above
 * and returns at once on any other, so when none of the three samples is
 * one of them the swing changes nothing. Read the three tiles first (the
 * tilemap directly on the 20x17 grid, as room_tile_at_px does; a sample in
 * the previous one's cell is that tile) and run the three touch_px calls,
 * unchanged and in order, only when one is reactive. */
static u8 cell_tile(u8 sx, u8 sy) {
    u8 tx = (u8)(sx >> 3), ty = (u8)(sy >> 3);
    if (tx < ROOM_W && ty < ROOM_H) return (u8)(room_tilemap[ty][tx] & 0x7F);
    return room_tile_at_px(sx, sy);
}

static u8 reactive(u8 t) {
    return t == BGT_CRYSTAL || t == BGT_POT || t == BGT_WALL_CRACK || t == BGT_PILLAR;
}

u8 sword_touch_quiet(u8 x0, u8 y0, u8 x1, u8 y1) BANKED {
    u8 tx, ty, tx0 = (u8)(x0 >> 3), tx1 = (u8)(x1 >> 3), ty1 = (u8)(y1 >> 3);
    for (ty = (u8)(y0 >> 3); ty <= ty1; ++ty)
        for (tx = tx0; tx <= tx1; ++tx)
            if (reactive(cell_tile((u8)(tx << 3), (u8)(ty << 3)))) return 0;
    return 1;
}

/* Three samples in a fixed order: centre, tip edge, near (body-side) edge.
 * Every live blade segment runs this every frame (#763). It used to build
 * an i16 samples[3][2] array on the stack, ~4.6k clocks a call; the same
 * points now go straight to touch_px. */
void sword_touch_tiles(entity_t *e, u8 dir) BANKED {
    u8 hb = e->hitbox;
    u8 w = (u8)(hb >> 4);
    u8 h = (u8)(hb & 0x0F);
    i8 dx = dir8_dx[dir], dy = dir8_dy[dir];
    u8 cx = (u8)(w >> 1), cy = (u8)(h >> 1);
    u8 fx = w ? (u8)(w - 1) : 0, fy = h ? (u8)(h - 1) : 0;
    /* Tip and near (body-side) offsets per axis, as u8: the nested i16
     * ternaries compiled to ~375 instructions (#1166). Same points. */
    u8 tipx, nearx, tipy, neary;
    if (dx > 0) { tipx = fx; nearx = 0; }
    else if (dx < 0) { tipx = 0; nearx = fx; }
    else { tipx = cx; nearx = cx; }
    if (dy > 0) { tipy = fy; neary = 0; }
    else if (dy < 0) { tipy = 0; neary = fy; }
    else { tipy = cy; neary = cy; }
    /* Offsets are at most 14, so a box origin of 0..240 keeps every
     * sample a non-negative byte: touch_px's own sx/sy < 0 skip and the
     * i16 sums below are those bytes. */
    if ((u16)e->x <= 240 && (u16)e->y <= 240) {
        u8 px = (u8)e->x, py = (u8)e->y;
        u8 ax = (u8)(px + cx), ay = (u8)(py + cy);
        u8 bx = (u8)(px + tipx), by = (u8)(py + tipy);
        u8 qx = (u8)(px + nearx), qy = (u8)(py + neary);
        if (!reactive(cell_tile(ax, ay))
            && (((ax ^ bx) | (ay ^ by)) < 8 ? 1 : !reactive(cell_tile(bx, by)))
            && !reactive(cell_tile(qx, qy)))
            return;
    }
    {
        i16 px = (i16)e->x, py = (i16)e->y;
        touch_px(e, (i16)(px + cx), (i16)(py + cy));
        touch_px(e, (i16)(px + tipx), (i16)(py + tipy));
        /* Near (body-side) edge too: a 12x12 slash box tucked against the
         * body can cover a crystal cell with neither its center nor its tip. */
        touch_px(e, (i16)(px + nearx), (i16)(py + neary));
    }
}

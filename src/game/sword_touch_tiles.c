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

/* Three samples in a fixed order: centre, tip edge, near (body-side) edge.
 * Every live blade segment runs this every frame (#763). It used to build
 * an i16 samples[3][2] array on the stack, ~4.6k clocks a call; the same
 * points now go straight to touch_px. */
void sword_touch_tiles(entity_t *e, u8 dir) BANKED {
    i16 px = (i16)e->x, py = (i16)e->y;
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
    touch_px(e, (i16)(px + cx), (i16)(py + cy));
    touch_px(e, (i16)(px + tipx), (i16)(py + tipy));
    /* Near (body-side) edge too: a 12x12 slash box tucked against the
     * body can cover a crystal cell with neither its center nor its tip. */
    touch_px(e, (i16)(px + nearx), (i16)(py + neary));
}

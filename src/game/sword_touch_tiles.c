#pragma bank 44
// #1166: bank 44 (bank 26 had no room for the stab touches); its callers
// reach it through BANKED calls.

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

/* The swing may still turn the fixture at (tx, ty). Each caller strikes it
 * itself, behind its own puzzle kind (scripts/check_puzzle_overlay.py), and
 * then vane_mark()s it. */
static u8 vane_free(u8 tx, u8 ty) {
    u8 i;
    for (i = 0; i < sword_vane_n; ++i)
        if (sword_vane_x[i] == tx && sword_vane_y[i] == ty) return 0;
    return sword_vane_n < SWING_VANES;
}

static void vane_mark(u8 tx, u8 ty) {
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
        && PRISM_IS_ORB(tx, ty)) {
        if (vane_free(tx, ty) && prism_strike(tx, ty)) vane_mark(tx, ty);
    } else if (t == BGT_CRYSTAL) room_break_crystal(tx, ty);
    else if (t == BGT_POT) room_break_pot(tx, ty);
    // Shardclaw (#210) bites the amber cracked walls it overlaps.
    // Plain walls and cover stay bomb-only. A MAX blade does so only
    // while the Claw Sword is worn (slice 3: the MAX is the champion's).
    else if (t == BGT_WALL_CRACK && CLAW_FORM() == CLAW_SHARD
        && (!(e->ai_data[7] & SWORD_MAX_BLADE) || player_has_claw_sword()))
        room_open_secret(tx, ty);
    else if (t == BGT_PILLAR && room_puzzle_kind == PUZZLE_SUN_LATTICE) {
        if (vane_free(tx, ty) && sun_lattice_strike(tx, ty)) vane_mark(tx, ty);
    }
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

/* #1166: the long stab's touches, once for the whole blade. Each live
 * segment, in slot order (wolfkin_stab_live, set by wolfkin_stab_update),
 * samples the same three points as sword_touch_tiles, in the same order.
 * A sample in either of the last two cells touched is skipped: every tile
 * touch_px acts on leaves a tile it ignores (crystal and pot to floor,
 * crack to door) or strikes a vane or orb once a swing, so a second touch
 * of a cell in the same frame never acts. The segments abut, so most
 * samples repeat a recent cell. */
static u16 seen0, seen1;

static void touch_once(entity_t *e, i16 sx, i16 sy) {
    u16 cell;
    if (sx < 0 || sy < 0) return;
    cell = (u16)(((u16)sx >> 3) << 8) | (u8)((u16)sy >> 3);
    if (cell == seen0 || cell == seen1) return;
    seen1 = seen0;
    seen0 = cell;
    /* touch_px acts only on a reactive tile: read it on the byte grid as
     * sword_touch_tiles does (cell_tile), and leave on any other. */
    if (!((u16)sx >> 8) && !((u16)sy >> 8) && !reactive(cell_tile((u8)sx, (u8)sy)))
        return;
    touch_px(e, sx, sy);
}

/* A cardinal stab whose live segments share one cross position and box:
 * every sample (centre, tip and near; on a cardinal blade the tip and near
 * samples sit on the centre line too) lies on the blade's centre line,
 * inside the covering box (wolfkin_stab_box). So when no cell on that line
 * is one of the four tiles touch_px acts on, the swing changes nothing
 * this frame. Returns 1 when one is, and the segments' own samples then
 * run in their order. Cells left of or above the map are skipped, as
 * touch_px skips them. */
/* #1166 round 6: one collision tile by cell, masked like room_tile_at_px. */
static u8 cell_at(u8 tx, u8 ty) {
    if (tx < ROOM_W && ty < ROOM_H) return (u8)(room_tilemap[ty][tx] & 0x7F);
    return room_tile_at_px((i16)tx << 3, (i16)ty << 3);
}

static u8 line_reactive(void) {
    entity_t *e = &entities[wolfkin_stab_live[0]];
    u8 hb = e->hitbox, k;
    u8 vertical = (u8)(!(wolfkin_stab_key & 2));      /* dir 0 or 4 */
    i16 a, b, c;
    for (k = 1; k < wolfkin_stab_live_n; ++k) {
        entity_t *f = &entities[wolfkin_stab_live[k]];
        if (f->hitbox != hb || (vertical ? f->x != e->x : f->y != e->y))
            return 1;
    }
    if (vertical) {
        c = (i16)(e->x + (u8)((hb >> 4) >> 1));        /* x + cx */
        a = wolfkin_stab_box[1];
        b = (i16)(wolfkin_stab_box[3] - 1);
    } else {
        c = (i16)(e->y + (u8)((hb & 0x0F) >> 1));      /* y + cy */
        a = wolfkin_stab_box[0];
        b = (i16)(wolfkin_stab_box[2] - 1);
    }
    if (c < 0) return 0;
    if (a < 0) a = 0;
    if (a > b) return 0;
    /* #1166 round 6: one probe per cell from a's to b's, as the pixel walk
     * (a = (a | 7) + 1) visited them. Every probe is on the non-negative
     * grid, where room_tile_at_px answers from the cell alone, so a cell of
     * the 20x17 compact map is read in place. */
    {
        u8 lo = (u8)((u16)a >> 3), hi = (u8)((u16)b >> 3);
        u8 cc = (u8)((u16)c >> 3);
        for (;;) {
            if (reactive(vertical ? cell_at(cc, lo) : cell_at(lo, cc)))
                return 1;
            if (lo == hi) return 0;
            ++lo;
        }
    }
}

void sword_touch_stab(void) BANKED {
    u8 k, dir = (u8)(wolfkin_stab_key & 7);
    i8 dx = dir8_dx[dir], dy = dir8_dy[dir];
    if (!(dir & 1) && !line_reactive()) return;
    seen0 = seen1 = 0xFFFF;
    for (k = 0; k < wolfkin_stab_live_n; ++k) {
        entity_t *e = &entities[wolfkin_stab_live[k]];
        u8 hb = e->hitbox;
        u8 w = (u8)(hb >> 4), h = (u8)(hb & 0x0F);
        u8 cx = (u8)(w >> 1), cy = (u8)(h >> 1);
        u8 fx = w ? (u8)(w - 1) : 0, fy = h ? (u8)(h - 1) : 0;
        u8 tipx, nearx, tipy, neary;
        i16 px = e->x, py = e->y;
        if (dx > 0) { tipx = fx; nearx = 0; }
        else if (dx < 0) { tipx = 0; nearx = fx; }
        else { tipx = cx; nearx = cx; }
        if (dy > 0) { tipy = fy; neary = 0; }
        else if (dy < 0) { tipy = 0; neary = fy; }
        else { tipy = cy; neary = cy; }
        touch_once(e, (i16)(px + cx), (i16)(py + cy));
        touch_once(e, (i16)(px + tipx), (i16)(py + tipy));
        touch_once(e, (i16)(px + nearx), (i16)(py + neary));
    }
}

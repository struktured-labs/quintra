#pragma bank 43
// #1166: Wolfkin's long stab, one segment's frame. Split from
// wolfkin_sword.c (bank 28 has no room), same writes in the same order.
#include <gb/gb.h>

#include "core/types.h"
#include "game/entity.h"
#include "game/player.h"
#include "game/projectile.h"
#include "game/wolfkin_sword.h"
#include "game/wolfkin_max.h"


/* #1166: the stab's per-frame update, table driven. Every stab segment of
 * every swing ran the generic path: the slash and spin tests, spin_step
 * twice for a blank flag the stab never reads, body_edge_x/y, along() and
 * the blade_tile chain, ~5k clocks a segment a frame in the stage-4 arena.
 * Same writes, same order: age, x/y/vx/vy (place_seg's stab branch), the
 * tile touch, the tile and flip (stab_tile/blade_tile), the Sword Dive leg.
 * Indexed by dir8 (N, NE, E, SE, S, SW, W, NW). */
static const i8 stab_ex[8] = { 4, 16, 16, 16, 4, -8, -8, -8 };   /* body_edge_x */
static const i8 stab_ey[8] = { -8, -8, 4, 16, 16, 16, 4, -8 };   /* body_edge_y */
static const u8 stab_base[8] = {   /* (u8): SDCC 4.5.1 warns 158 on >= 128 */
    (u8)SPR_CLAW_V, (u8)SPR_CLAW_DIAG, (u8)SPR_CLAW_H, (u8)SPR_CLAW_DIAG,
    (u8)SPR_CLAW_V, (u8)SPR_CLAW_DIAG, (u8)SPR_CLAW_H, (u8)SPR_CLAW_DIAG };
static const u8 stab_flip[8] = {
    0, 0, 0, PROJ_VIS_FLIP_Y,
    PROJ_VIS_FLIP_Y, PROJ_VIS_FLIP_X | PROJ_VIS_FLIP_Y, PROJ_VIS_FLIP_X, PROJ_VIS_FLIP_X };

void wolfkin_stab_update(entity_t *e) BANKED {
    u8 dir = (u8)(e->ai_data[7] & 7);
    u8 maxb = (u8)(e->ai_data[7] & SWORD_MAX_BLADE);
    u8 age = e->ai_data[0];
    u8 seg = e->state;
    u8 n, off, last;
    i8 dx = dir8_dx[dir], dy = dir8_dy[dir];
    i16 x, y;
    if (age < 0xF0) e->ai_data[0] = ++age;
    n = seg;
    if (age < n) n = age;               /* thrust grows out from the hand */
    off = (u8)(n << 3);
    if (dir & 1) off = (u8)(off - (u8)(n << 1));    /* DIAG_STEP 6 */
    x = (i16)(player.x + stab_ex[dir]);
    y = (i16)(player.y + stab_ey[dir]);
    if (dx > 0) x = (i16)(x + off); else if (dx < 0) x = (i16)(x - off);
    if (dy > 0) y = (i16)(y + off); else if (dy < 0) y = (i16)(y - off);
    e->x = (ppos_t)x;
    e->y = (ppos_t)y;
    e->vx = 0;
    e->vy = 0;
    sword_touch_tiles(e, dir);
    last = (u8)((dir & 1) ? WOLFKIN_DIAG_SEGS - 1 : WOLFKIN_STAB_SEGS - 1);
    if (age < last && seg >= age) {
        if (seg > age) {
            e->sprite_tile = (u8)SPR_CLAW_BLANK;
            e->ai_data[4] = 0;
            goto leg;
        }
        seg = last;
    }
    e->sprite_tile = (u8)(stab_base[dir] + seg);
    e->ai_data[4] = stab_flip[dir];
leg:
    /* Sword Dive: hits knock along the leg (away, then home). */
    if (maxb) {
        e->vx = wolfkin_max_leg_dx;
        e->vy = wolfkin_max_leg_dy;
    }
}

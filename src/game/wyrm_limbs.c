#pragma bank 68   /* pinned: banks 1-63 are full (CLAUDE.md) */
// Rimeweaver's frost limbs (#1904): see wyrm_limbs.h.
#include <gb/gb.h>
#include <gb/cgb.h>

#include "game/boss_floor.h"
#include "game/frost_wyrm.h"
#include "game/boss_phase.h"
#include "game/player.h"
#include "game/room.h"
#include "game/run_state.h"
#include "game/wyrm_limbs.h"

#include "game/wyrm_limbs_gen.h"

#define LIMB_W 3
#define LIMB_H 5
#define LIMB_DY 2                // rows below the body's top
#define ATTR_LIMB (0x08 | 5)     // his body's palette, VRAM bank 1
#define MIRROR 0x20
#define TX_FIRST 1               // the arena's floor columns
#define TX_LAST 26
#define LONG(t) (RUN_IS_EASY() ? (u8)((t) + ((t) >> 1)) : (u8)(t))

u8 wy_limb[2];
u8 wy_slam;
static u8 at_x[2], at_y[2];      // where each stands on screen

static u8 limb_x(u8 side) {
    return side ? (u8)(wy_tx + WYRM_W) : (u8)(wy_tx - LIMB_W);
}

// Room beside him: not at the wall's post (wy_tx is at least 1).
static u8 fits(u8 side) {
    return side ? wy_tx + WYRM_W + LIMB_W - 1 <= TX_LAST : wy_tx >= LIMB_W + TX_FIRST;
}

// The pose his mode asks of a limb.
static u8 wanted(u8 side) {
    if (wy_act > 1 || wy_sunk || wy_dead || !fits(side)) return LIMB_NONE;
    switch (wy_mode) {
    case WM_IDLE:
        return wy_t < (u8)(wyrm_spread_ticks() + 24) ? LIMB_SPREAD : LIMB_REST;
    case WM_SLAM:
        if (side != wy_slam) return LIMB_REST;
        return wy_t < WY_SLAM_RAISE ? LIMB_SPREAD : LIMB_SLAM;
    case WM_SWAY:
    case WM_REAR:
    case WM_INHALE:
    case WM_BREATH:
        return LIMB_REST;
    }
    return LIMB_NONE;            // a lunge, an open head, the doom
}

static void row(u8 x, u8 y, u8 n, u8 *tile, u8 *at) {
    VBK_REG = 0; set_bkg_tiles(x, y, n, 1, tile);
    VBK_REG = 1; set_bkg_tiles(x, y, n, 1, at);
    VBK_REG = 0;
}

static void draw(u8 side) {
    u8 tile[LIMB_W], at[LIMB_W], r, c, t;
    u8 x = at_x[side], y = at_y[side];
    const u8 *m = limb_map + (u8)((wy_limb[side] - 1) * (LIMB_W * LIMB_H));
    for (r = 0; r < LIMB_H; ++r, ++y, m += LIMB_W) {
        for (c = 0; c < LIMB_W; ++c) {
            t = m[side ? c : (u8)(LIMB_W - 1 - c)];
            tile[c] = t;
            at[c] = side ? ATTR_LIMB : ATTR_LIMB | MIRROR;
            if (t == 0xFF) room_floor_cell((u8)(x + c), y, &tile[c], &at[c]);
        }
        row(x, y, LIMB_W, tile, at);
    }
}

// The floor back where the limb stood; his body has already drawn over what
// it covers, and the cells of a limb about to be drawn at (nx, ny) are its own.
static void lift(u8 side, u8 nx, u8 ny) {
    u8 tile, at, r, c, x, y;
    for (r = 0; r < LIMB_H; ++r) {
        y = (u8)(at_y[side] + r);
        for (c = 0; c < LIMB_W; ++c) {
            x = (u8)(at_x[side] + c);
            if ((u8)(x - wy_tx) < WYRM_W && (u8)(y - wy_ty) < WYRM_H) continue;
            if ((u8)(x - nx) < LIMB_W && (u8)(y - ny) < LIMB_H) continue;
            room_floor_cell(x, y, &tile, &at);
            row(x, y, 1, &tile, &at);
        }
    }
}

void wyrm_limbs_tick(void) BANKED {
    u8 side, p, x, y;
    for (side = 0; side < 2; ++side) {
        p = wanted(side);
        x = limb_x(side);
        y = (u8)(wy_ty + LIMB_DY);
        if (p == wy_limb[side] && (!p || (x == at_x[side] && y == at_y[side]))) continue;
        if (wy_limb[side]) {
            if (!p) lift(side, 0xF0, 0xF0);
            else if (x != at_x[side] || y != at_y[side]) lift(side, x, y);
        }
        wy_limb[side] = p;
        at_x[side] = x;
        at_y[side] = y;
        if (p) draw(side);
        return;                  // one a tick
    }
}

void wyrm_limbs_stamp(void) BANKED {
    u8 side;
    if (wy_act > 1) return;
    VBK_REG = 1;
    set_bkg_data(LIMB_TILE0, LIMB_TILES, limb_tiles);
    VBK_REG = 0;
    for (side = 0; side < 2; ++side)
        if (wy_limb[side]) draw(side);
}

void wyrm_limbs_clear(void) BANKED {
    u8 side;
    for (side = 0; side < 2; ++side) {
        if (wy_limb[side]) lift(side, 0xF0, 0xF0);
        wy_limb[side] = LIMB_NONE;
    }
}

u8 wyrm_spread_ticks(void) BANKED { return LONG(WY_SPREAD_TICKS); }

u8 wyrm_slam_tick(u8 t) BANKED {
    if (t == 1) {
        // The hero's side, or the only one with room for the limb.
        wy_slam = (u8)(player.x + 8) >= (u8)(wy_tx * 8 + 40);
        if (!fits(wy_slam)) wy_slam ^= 1;
    }
    if (t == WY_SLAM_RAISE) {
        boss_floor_add(BF_WATER, wy_slam ? (u8)(wy_tx + WYRM_W) : (u8)(wy_tx - WY_SLAM_W),
                       WY_SLAM_TY, WY_SLAM_W, WY_SLAM_H, WY_SLAM_WARN, WY_SLAM_ICE);
        room_shake(1, 6);
    }
    return t >= (u8)(WY_SLAM_RAISE + LONG(WY_SLAM_WARN));
}

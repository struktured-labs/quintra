#pragma bank 44   // beside trap_magma.c, whose helpers it shares (trap_floor.h)
// Spike wheels (#1376): a solid 2x2 hub with one arm of spiked balls (two
// opposite arms from Shadow Keep on) that snaps round it through eight
// angles on a steady beat, clockwise or counter-clockwise.
//
//   . . . . . . . .      angle 0 (north): the arm runs up from the hub's
//   . . . . o . . .      right column; each quarter turn maps it onto the
//   . . . . o . . .      next side (east from the lower row, south from the
//   . . . . o . . .      left column, west from the upper row), so the
//   . . . H H . . .      eight positions are one pinwheel. Straight arms are
//   . . . H H . . .      three balls, diagonal arms two (the same reach).
//   . . . . . . . .
//   . . . . . . . .      The sweep is the 8x8 tiles round the hub.
//
// Fair first: WHEEL_SHADOW_PASSES before each step the arm's next position
// shows as a dim shadow (harmless), so the hero sees where it will land.
// Only the lit balls hurt: half a heart, like the floor spikes. Enemies walk
// over balls and shadows unharmed (both are floor to them, room_world.c), so
// a turning arm can never wall a monster in; shots fly over them too.
//
// BG only, no OBJ: the OAM cap and the 10-per-line limit never see it. The
// ball and shadow are logical tiles 26 and 27, the Will bar's tiles in VRAM
// bank 0 (window only); their art lives at bank-1 tiles 26 and 27 (the
// Riftwild atlas only) in the amber crack palette, uploaded on entry and at
// every step, which heals anything that overwrote them.

#include <gb/gb.h>
#include <gb/cgb.h>

#include "core/types.h"
#include "game/entity.h"
#include "game/player.h"
#include "game/procgen.h"
#include "game/room.h"
#include "game/run_state.h"
#include "game/trap_hazards.h"
#include "game/trap_magma.h"
#include "game/trap_floor.h"
#include "render/tiles.h"

#include "game/trap_wheel_art.h"

#define WS WHEEL_S

// The arm's cells per angle, relative to the hub's top-left tile.
static const u8 arm_len[8] = { 3, 2, 3, 2, 3, 2, 3, 2 };
static const i8 arm_dx[8][3] = {
    { 1, 1, 1 }, { 2, 3, 0 }, { 2, 3, 4 }, { 2, 3, 0 },
    { 0, 0, 0 }, { -1, -2, 0 }, { -1, -2, -3 }, { -1, -2, 0 },
};
static const i8 arm_dy[8][3] = {
    { -1, -2, -3 }, { -1, -2, 0 }, { 1, 1, 1 }, { 2, 3, 0 },
    { 2, 3, 4 }, { 2, 3, 0 }, { 0, 0, 0 }, { -1, -2, 0 },
};

static void wheel_upload(void) {
    VBK_REG = 1;
    set_bkg_data(BGT_WHEEL_BALL, 1, wheel_ball_art);
    set_bkg_data(BGT_WHEEL_SHADOW, 1, wheel_shadow_art);
    VBK_REG = 0;
}

// Every arm at `angle` (and the opposite one) becomes tile/attr. draw = 0
// writes the backing store only (room entry, before the room is drawn).
static void arms(u8 angle, u8 tile, u8 attr, u8 draw) {
    u8 n, k, a = angle;
    for (n = 0; n < WS->arms; ++n) {
        for (k = 0; k < arm_len[a]; ++k) {
            u8 x = (u8)(WS->hx + arm_dx[a][k]);
            u8 y = (u8)(WS->hy + arm_dy[a][k]);
            tf_set_raw(x, y, tile);
            if (draw) tf_draw_cell(x, y, tile, attr);
        }
        a = (u8)((a + 4) & 7);
    }
}

// An enemy starts on (or beside) a cell of the arm at `angle`.
static u8 arm_spawn(u8 angle) {
    u8 n, k, a = angle;
    for (n = 0; n < WS->arms; ++n) {
        for (k = 0; k < arm_len[a]; ++k) {
            u8 x = (u8)(WS->hx + arm_dx[a][k]);
            u8 y = (u8)(WS->hy + arm_dy[a][k]);
            if (tf_enemy_near((u8)(x - 1), (u8)(y - 1), (u8)(x + 1), (u8)(y + 1)))
                return 1;
        }
        a = (u8)((a + 4) & 7);
    }
    return 0;
}

// A hub at (hx, hy) needs the whole sweep, the square r tiles out round it
// (8x8 for the wheel's r = 3), on plain floor (off the Law cells), every
// door four tiles clear of it and the hero three tiles clear. The arm
// never seals a route: it only ever covers a few tiles of an open square,
// and they hurt rather than block. Enemies may start in the sweep (they
// walk over the arm unharmed), but never on the hub or its ring. The
// thorn bloom's pod (trap_thorn.c) uses the same rules at r = 3 or 2.
// A pickup whose 16 px box overlaps tiles x0..x1, y0..y1. The solid 2x2
// centre (a wheel's hub, a thorn pod) must not bury one: procgen places
// rewards (a sigil-room pickup, say) before the floor hazards, and a pickup
// under a solid tile can't be collected (test_pickup_reachability).
static u8 pickup_near(u8 x0, u8 y0, u8 x1, u8 y1) {
    u8 i;
    i16 l = (i16)x0 << 3, t = (i16)y0 << 3;
    i16 rt = ((i16)x1 << 3) + 8, b = ((i16)y1 << 3) + 8;
    for (i = 0; i < MAX_ENTITIES; ++i) {
        i16 ex, ey;
        if (!(entities[i].flags & EF_ACTIVE)
            || entities[i].type != ENT_PICKUP) continue;
        ex = FIX8_TO_INT(entities[i].x);
        ey = FIX8_TO_INT(entities[i].y);
        if (ex + 16 > l && ex < rt && ey + 16 > t && ey < b) return 1;
    }
    return 0;
}

static u8 site_ok(u8 hx, u8 hy, u8 r) {
    u8 x0 = (u8)(hx - r), y0 = (u8)(hy - r);
    u8 x1 = (u8)(hx + 1 + r), y1 = (u8)(hy + 1 + r);
    if (x0 < 1 || y0 < 1 || (u8)(x1 + 2) > tf_world_w
        || (u8)(y1 + 2) > tf_world_h) return 0;
    // Plain floor off the Law cells, a row of the floor map at a time
    // (#1490): the same test as tf_plain_floor(tf_tile_at) and tf_law_cell
    // a tile, which cost a Toxic Mire court ~35 frames of black.
    if (!trap_floor_box_ok(x0, y0, x1, y1)) return 0;
    if (tf_hero_within(x0, y0, x1, y1, 3)) return 0;
    // Nor across another hazard's ground (#1439): a press plate or a
    // pendulum's swing reads as plain floor.
    if (!trap_box_clear(x0, y0, x1, y1)) return 0;
    if (tf_enemy_near((u8)(hx - 1), (u8)(hy - 1), (u8)(hx + 2), (u8)(hy + 2)))
        return 0;
    if (pickup_near(hx, hy, (u8)(hx + 1), (u8)(hy + 1))) return 0;
    return !tf_door_near((i8)(x0 - 4), (i8)(y0 - 4), (i8)(x1 + 4), (i8)(y1 + 4));
}

// The first square of reach r, walking a grid of every other tile (hx from
// r + 1) from seed s with a prime stride, whose 2x2 centre (*hx, *hy)
// passes site_ok; 0 when the room has none.
//
// The walk visits c = (start + k * step) % n split into (c % cols,
// c / cols). It steps c and its split together, dividing only when c
// wraps (about `step` times a walk), not three u16 divisions a candidate
// (#1490). n >= 25 > step, so one subtraction wraps it.
u8 tf_find_sweep(u8 s, u8 r, u8 *hx, u8 *hy) {
    u8 cols, rows, step, cx, cy, lo = (u8)(r + 1), span = (u8)(2 * r + 4);
    u16 n, k, c;
    if (tf_world_w < (u8)(span + 8) || tf_world_h < (u8)(span + 8)) return 0;
    cols = (u8)(((tf_world_w - span) >> 1) + 1);
    rows = (u8)(((tf_world_h - span) >> 1) + 1);
    n = (u16)cols * rows;
    c = (u16)(s % n);
    step = (n % 7u) ? 7 : (n % 11u) ? 11 : 1;
    cx = (u8)(c % cols);
    cy = (u8)(c / cols);
    trap_floor_restart();
    for (k = 0; k < n; ++k) {
        *hx = (u8)(lo + (cx << 1));
        *hy = (u8)(lo + (cy << 1));
        if (site_ok(*hx, *hy, r)) return 1;
        c += step;
        if (c >= n) {
            c -= n;
            cx = (u8)(c % cols);
            cy = (u8)(c / cols);
        } else {
            cx += step;
            while (cx >= cols) {
                cx -= cols;
                ++cy;
            }
        }
    }
    return 0;
}

// The sweep reads as one clean square of the stage's plain floor, round a
// solid 2x2 centre of `hub` (backing store only: the room is drawn later).
void tf_clear_sweep(u8 hx, u8 hy, u8 r, u8 hub) {
    u8 i, j;
    for (j = (u8)(hy - r); j <= (u8)(hy + 1 + r); ++j)
        for (i = (u8)(hx - r); i <= (u8)(hx + 1 + r); ++i)
            tf_set_raw(i, j, BGT_FLOOR);
    tf_set_raw(hx, hy, hub);
    tf_set_raw((u8)(hx + 1), hy, hub);
    tf_set_raw(hx, (u8)(hy + 1), hub);
    tf_set_raw((u8)(hx + 1), (u8)(hy + 1), hub);
}

// trap_magma_prepare calls this in a dungeon room with no swells, from the
// Frost Vault (stage index 3) on, once the trap rules allowed the room.
void trap_wheel_prepare(u8 stage) BANKED {
    u8 r = trap_seed(TRAP_SALT_WHEEL_ROLL), s = trap_seed(TRAP_SALT_WHEEL_PLACE);
    u8 hx, hy, i;
    // Four rooms in seven roll for a wheel; the sweep needs a big open
    // square, which about half of the big rooms have. trap_hash's low bits
    // ignore the stage, so every roll here takes a modulo, which mixes
    // them all.
    if ((u8)(r % 7) >= 4) return;
    if (!tf_find_sweep(s, 3, &hx, &hy)) return;
    // ... nor where the arm starts: turn it to clear the spawns.
    WS->hx = hx;
    WS->hy = hy;
    WS->dir = ((u8)(r % 11) & 1) ? 1 : 7;
    WS->arms = (u8)((stage >= 5 && (u8)(r % 13) >= 6) ? 2 : 1);
    WS->angle = (u8)((u8)(r % 9) & 7);
    for (i = 0; i < 8 && arm_spawn(WS->angle); ++i)
        WS->angle = (u8)((WS->angle + 1) & 7);
    if (i == 8) return;
    // A beat and a half before the first step, so the hero sees it settled.
    WS->timer = WHEEL_STEP_PASSES + (WHEEL_STEP_PASSES >> 1);
    tf_clear_sweep(hx, hy, 3, BGT_PILLAR);
    arms(WS->angle, BGT_WHEEL_BALL, BGA_WHEEL, 0);
    magma_count = WHEEL_MARK;
    wheel_upload();
}

u8 trap_wheel_tick(u8 feet_tile) BANKED {
    u8 next = (u8)((WS->angle + WS->dir) & 7);
    if (WS->timer > 1) {
        if (--WS->timer == WHEEL_SHADOW_PASSES) {
            // The telegraph: where the arm lands next.
            wait_vbl_done();
            arms(next, BGT_WHEEL_SHADOW, BGA_WHEEL, 1);
        }
    } else {
        wait_vbl_done();
        arms(WS->angle, BGT_FLOOR, BGPAL_FLOOR, 1);
        arms(next, BGT_WHEEL_BALL, BGA_WHEEL, 1);
        WS->angle = next;
        WS->timer = WHEEL_STEP_PASSES;
        wheel_upload();
    }
    if (feet_tile == BGT_WHEEL_BALL && !player.iframes) return tf_hurt(1, 40);
    return 0;
}

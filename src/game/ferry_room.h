#ifndef QUINTRA_GAME_FERRY_ROOM_H
#define QUINTRA_GAME_FERRY_ROOM_H

#include <gb/gb.h>
#include "core/types.h"

// The Mire Ferry (#996): one optional pocket in Toxic Mire with choice
// keys, a flip conveyor and the lure. Spec:
// docs/superpowers/specs/2026-12-12-mire-ferry-addendum.md.
// It runs through the Rime chamber's hooks as rime_live == 3, shares the
// Stone Jagger's position (rime_jx/jy) and art, and carries the lure as
// rime_charge so the Pack TOOL row focuses it. WRAM only: no solved bit.

#define FERRY_STAGE 4           // bosses_beaten: Toxic Mire
#define FERRY_X0 18             // world tile of the pocket's top-left wall
#define FERRY_Y0 11
#define FERRY_W 12
#define FERRY_H 18
// Bottom of the enemy keep-out (entity centre, px): the bottom of the 31-row
// field, so the one-tile strip under the pocket holds no monster either,
// a small flier centred on the border row included (#1601, see rime_room.h).
#define FERRY_KEEP_Y1 ((FERRY_Y0 + FERRY_H + 2) * 8)
#define FERRY_ENTRY_Y 6         // west-wall entrance rows 6..7

// Local cells (add FERRY_X0 / FERRY_Y0 for world tiles).
#define FERRY_PED_HEART_X 2     // 2x2 pedestals on row 1
#define FERRY_PED_STAR_X 5
#define FERRY_PED_LURE_X 8
#define FERRY_PED_Y 1
#define FERRY_RESET_X 1         // 2x2 entrance reset plate
#define FERRY_RESET_Y 4
#define FERRY_FLIP_X 6          // 2x2 flip plate
#define FERRY_FLIP_Y 9
#define FERRY_LANE_Y 11         // lane rows 11..12
#define FERRY_LANE_X0 3         // belt columns 3..8
#define FERRY_LANE_X1 8
#define FERRY_REST_X 9          // Jagger rest (9..10)
#define FERRY_W_X 1             // weight plate (1..2, 11..12)
#define FERRY_PREVIEW_Y 13      // fixed west belt (9..10, 13)
#define FERRY_GATE_X 5          // gate (5..6, 14)
#define FERRY_GATE_Y 14
#define FERRY_STAR_X 5          // Star door (5..6, 8)
#define FERRY_STAR_Y 8
#define FERRY_HEART_W_X 3       // Heart doors (3, 15..16) and (8, 15..16)
#define FERRY_HEART_E_X 8
#define FERRY_HEART_Y 15
#define FERRY_GOAL_X 9          // vault goal (9..10, 16)
#define FERRY_GOAL_Y 16
#define FERRY_COIN_X 1          // closet payout spot
#define FERRY_COIN_Y 16
#define FERRY_GUIDE_X 9         // ferry guide (9..10, 4..5), entry hall
#define FERRY_GUIDE_Y 4
#define FERRY_CUE_Y0 9          // past the Star door: the START cue repeats

// Key types (bits of ferry_held / ferry_ped).
#define FERRY_HEART 1
#define FERRY_STAR  2
// Doors (bits of ferry_open).
#define FERRY_DOOR_STAR    1
#define FERRY_DOOR_HEART_W 2
#define FERRY_DOOR_HEART_E 4
// Once-per-build payouts (bits of ferry_paid).
#define FERRY_PAID_COIN  1
#define FERRY_PAID_VAULT 2

#define FERRY_J_IDLE    0
#define FERRY_J_SEEK    1
#define FERRY_J_SETTLED 2

extern u8 ferry_held, ferry_ped, ferry_open, ferry_paid;
extern u8 ferry_dir;            // 0 east, 1 west
extern u8 ferry_gate, ferry_wpress;
extern u8 ferry_lure;           // 0 pedestal, 1 carried, 2 down
extern u8 ferry_lx, ferry_ly;   // dropped lure world px
extern u8 ferry_jst;
extern u8 ferry_refusals;       // telemetry: refused bumps and drops
extern u8 ferry_hints;          // telemetry: START cues shown for the lure

// Belt cells draw BGT_FLOOR2 in the door palette; west is X-flipped.
#define FERRY_WX(lx) ((u8)(FERRY_X0 + (lx)))
#define FERRY_WY(ly) ((u8)(FERRY_Y0 + (ly)))
#define FERRY_BELT_ATTR(x, y) ((u8)(3 /* BGPAL_DOOR */ | \
    (((y) == FERRY_WY(FERRY_PREVIEW_Y) \
        || (ferry_dir && (y) < FERRY_WY(FERRY_PREVIEW_Y))) ? 0x20 : 0)))
// The room renderer's attribute for (x, y): 0xFF unless it is a belt.
u8 ferry_attr_at(u8 x, u8 y, u8 tile) BANKED;
#define FERRY_ATTR_AT(x, y, tile) ferry_attr_at((x), (y), (tile))

u8 ferry_prepare(void) BANKED;
void ferry_tick(void) BANKED;
void ferry_reset(void) BANKED;
void ferry_drop_lure(void) BANKED;

#endif

// Riftwild hidden mini dungeons. Each region hides three, none signposted:
//  0. the fairy ring (#1274): a Morningstar swung inside a ring of stumps
//     opens a stair in its heart (spec 2026-12-15-riftwild-fairy-ring.md);
//  1. secret rock A and 2. secret rock B (#1278): one field rock in a short
//     row breaks to a bomb, a Rift Bomb or the Morningstar and leaves a stair
//     (spec 2026-12-15-riftwild-secret-rocks.md).
// Each dungeon is three compact rooms (entry, trial, reward) on world_screen
// RIFT_HIDDEN_SCREEN_BASE + dungeon * 3 + room.
#ifndef QUINTRA_GAME_RIFTWILD_HIDDEN_H
#define QUINTRA_GAME_RIFTWILD_HIDDEN_H

#include <gb/gb.h>
#include "core/types.h"

#define RIFT_HIDDEN_SCREEN_BASE 51
#define RIFT_RING_ROOMS         3   // rooms per hidden dungeon
#define RIFT_HIDDEN_DUNGEONS    3   // ring, rock A, rock B
#define RIFT_HIDDEN_SCREEN_END  \
    (RIFT_HIDDEN_SCREEN_BASE + RIFT_HIDDEN_DUNGEONS * RIFT_RING_ROOMS)
// riftwild_den_armed bit: the current field or room needs riftwild_hidden_tick.
#define RIFT_HIDDEN_ARMED       0x04
// The fairy-ring set piece (riftwild_setpiece.c piece 9): 7x7, heart at +3.
#define RIFT_RING_PIECE         9
#define RIFT_RING_SIZE          7

// The secret rock row (#1278): four field stones at x 13..16 on row 14 or
// 15, inside a cleared patch (x 10..19, y 12..17, metatile aligned) the
// set-piece pass keeps free: two clear tiles past each end of the row (the
// hero body is 12 px) and above and below it, so it never walls a route. riftwild_rock_here() packs the current field's secret rock:
// bits 0..1 its column in the row, bit 2 the lower row, bit 3 "draw the
// hairline crack" (rock with the crack and not yet broken), bit 4 rock B.
#define RIFT_ROCK_BOX_X0   10
#define RIFT_ROCK_BOX_X1   19
#define RIFT_ROCK_BOX_LO   12   // rows
#define RIFT_ROCK_BOX_HI   17
#define RIFT_ROCK_ROW_X    13
#define RIFT_ROCK_ROW_LEN  4
#define RIFT_ROCK_CRACK    0x08
#define RIFT_ROCK_IS_B     0x10
#define RIFT_ROCK_X(r)     ((u8)(RIFT_ROCK_ROW_X + ((r) & 3)))
#define RIFT_ROCK_Y(r)     ((u8)(14 + (((r) >> 2) & 1)))

// This region's ring field (an ordinary field), or 0xFF.
u8 riftwild_ring_field(void) BANKED;
// This region's secret rock field, k = 0 (rock A) or 1 (rock B), or 0xFF.
u8 riftwild_rock_field(u8 k) BANKED;
// The secret rock in the current field (packed as above), or 0xFF.
u8 riftwild_rock_here(void) BANKED;
// Field post-pass, after riftwild_den_stamp_field: an opened ring or rock
// keeps its stair, and those fields arm the per-frame tick.
void riftwild_ring_stamp_field(void) BANKED;
// A Morningstar swing has just started (secondary_heavy_fire).
void riftwild_ring_swing(void) BANKED;
// A heavy hit on a field stone at (tx, ty): reach 0 for a bomb burst tile or
// the Morningstar head, 3 for a Rift Bomb burst. 1 when it broke the rock.
u8 riftwild_rock_strike(u8 tx, u8 ty, u8 reach) BANKED;
// Echo Chime rung (riftwild_secret_chime).
void riftwild_ring_chime(void) BANKED;
// Per-frame while RIFT_HIDDEN_ARMED (riftwild_den_tick).
void riftwild_hidden_tick(void) BANKED;
// Room transaction for world_screen 51..59.
void riftwild_hidden_build_room(void) BANKED;

#endif

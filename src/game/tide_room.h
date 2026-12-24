#ifndef QUINTRA_GAME_TIDE_ROOM_H
#define QUINTRA_GAME_TIDE_ROOM_H
#include <gb/gb.h>
#include "core/types.h"
#include "game/spawn_reach.h"

// The Tidewell: one optional water floor pocket in Bloodmoon (stage 8),
// the deep-puzzles PR's first Zelda-style water room. It rides the Rime
// chamber's hooks as rime_live == 8 and reuses its per-dungeon solved bit,
// which is free in Bloodmoon.
//
// The pocket is a 5x9 grid of 2x2 cells with three tiers of floor:
//   dais     never floods                     (plain floor)
//   terrace  floods at high tide (2)          (cracked floor)
//   basin    floods at any tide above 0       (pebbled floor; reeds 'x'
//                                              take no crate)
// Two wheels move the tide. The Raise wheel (top right) answers a step or
// a player shot from anywhere in line with it; the Lower wheel answers only
// a step, and sits behind the Jagger's ground. Crates rest on dry floor
// (solid, pushable like a Push Seal crate) and float when the water rises
// (a raft the hero can stand on). Floating crates ride the basin currents
// one cell at a time and stop under the hero. The moon gate in front of the
// goal opens only at low tide with a crate on the weight plate.
//
// The Stone Jagger guards the crossing to the Lower wheel. At high tide the
// water drives it back to its roost and the bridge it walks floods behind
// it, so the hero can pass; lowering the tide lets it walk back. Two wall
// spouts keep firing across the pocket, and Bloodmoon's own monsters may
// wander in: monsters are a hindrance here, never a sacrifice.
//
// The water is rough: a hero who could swim (a Picsean, or anyone with
// the Tide Raft) is turned back at its edge like everyone else, so the
// rafts stay the only way across.
//
// Every state is WRAM, rebuilt on entry. Walking out of the pocket and
// Pack RESET ROOM both restore the entry state, so no move can softlock.
// scripts/test_tide_room.py parses the layout and proves it solvable.

#define TIDE_STAGE 7            // bosses_beaten: Bloodmoon (stage 8)
#define TIDE_X0 19              // world tile of the pocket's west wall
#define TIDE_Y0 11              // world tile of its north wall
#define TIDE_CW 5               // cells across
#define TIDE_CH 9               // cells down
#define TIDE_CRATES 2

// Cell (cx, cy) has its top-left tile at (TIDE_TX(cx), TIDE_TY(cy)). Every
// crate's origin tile is at x >= 20, outside room.c's own Push Seal shove.
#define TIDE_TX(cx) ((u8)(TIDE_X0 + 1 + ((cx) << 1)))
#define TIDE_TY(cy) ((u8)(TIDE_Y0 + 1 + ((cy) << 1)))

typedef struct {
    u8 tide;            // 0 low, 1 mid, 2 high
    u8 cx[TIDE_CRATES]; // crate cells
    u8 cy[TIDE_CRATES];
    u8 dirty[6];        // cells still to repaint (bit per cell)
    u8 push_dir;        // direction pressed into a crate, 0xFF none
    u8 push_t;          // frames it has been held
    u8 drift_t;         // frames to the next current step
    u8 wheel_t;         // frames to the next repeat on a held wheel
    u8 on_r, on_l;      // the hero's feet were on a wheel last frame
    u8 cool;            // debounce after a refusal or shot press
    u8 inside;          // the hero was inside the pocket last frame
    u8 fire_t;          // frames to the next spout shot
    u8 fire_n;          // which spout fires next
    u8 resets;          // telemetry: resets this visit
    u8 refusals;        // telemetry: refused wheel turns or shoves
    u8 moves;           // telemetry: tide changes + shoves this visit
} tide_state_t;
// Kite (608..619) and the Tone Path (620..641) share this scratch; only one
// pocket is live at a time, and the spawn flood stops at 607.
#define TIDE_SCRATCH_OFS 608
#define TIDE_S ((tide_state_t *)((u8 *)reach_queue + TIDE_SCRATCH_OFS))
#define tide_level    (TIDE_S->tide)

// The basin current, for its drifting foam (enemy_new_draw.c): it runs
// east along row 3 from (1, 3) to (4, 3), south down column 4 to (4, 7),
// then west into the weight plate (3, 7). Must match the layout's arrows
// (scripts/test_tide_room.py checks).
#define TIDE_CUR_X0 1
#define TIDE_CUR_Y0 3
#define TIDE_CUR_X1 4           // the east run ends, the south run starts
#define TIDE_CUR_Y1 7           // the south run ends, the west run starts
#define TIDE_CUR_X2 3           // the west run ends
#define TIDE_CUR_LEN ((u8)(((TIDE_CUR_X1 - TIDE_CUR_X0) + (TIDE_CUR_Y1 - TIDE_CUR_Y0) \
    + (TIDE_CUR_X1 - TIDE_CUR_X2)) << 4))

u8 tide_prepare(void) BANKED;
void tide_tick(void) BANKED;
void tide_reset(void) BANKED;

#endif

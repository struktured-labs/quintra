#ifndef QUINTRA_GAME_FORD_ROOM_H
#define QUINTRA_GAME_FORD_ROOM_H
#include <gb/gb.h>
#include "core/types.h"

// The Frost Ford (#994): one optional pocket in Frost Vault that teaches
// material rewrite with a walkable result. Re-scoped from #152 (M2 Cairn
// Ford), whose cairn <-> crystal switches the Ember Crucible (#331) already
// covers; what is new here is the ford, the twin switch plate and the
// off-camera blink. It rides the Rime chamber's hooks as rime_live == 5 and
// reuses its per-dungeon solved bit, which is free in Frost Vault.
//
//   Switch A (gold floor plate, twice) raises every bed to a CAIRN (rock).
//   Switch B (blue OBJ plate)         turns every cairn into a FORD (ice,
//                                     walkable) and back.
// Beds are a CHASM (black, solid) or a SILL (pebbled floor, walkable).
// A changes rock only (refused while fords are down); B is a dud until A
// has raised rock; neither raises rock on the hero. Plates answer a step
// or a player shot. All state is WRAM, rebuilt on entry; the reset plate
// and Pack RESET ROOM restore the entry state from anywhere.
//
// Palette is passability: a ford is the cracked floor in the crystal ramp
// (PUZZLE_ATTR_OVERRIDE), a cairn the wall ramp. Existing tiles only.

#define FORD_STAGE 3            // bosses_beaten: Frost Vault (stage 4)
#define FORD_X0 18              // world tile of the pocket's top-left wall
#define FORD_Y0 11
#define FORD_W 12
#define FORD_H 20

// Local cells (add FORD_X0 / FORD_Y0 for world tiles).
#define FORD_A_X 1              // 2x2 Switch A, foyer
#define FORD_A_Y 4
#define FORD_A2_X 9             // 2x2 twin Switch A, alcove
#define FORD_A2_Y 6
#define FORD_B_X 9              // 2x2 Switch B, alcove dead end
#define FORD_B_Y 1
#define FORD_RESET_X 3          // 2x2 entrance reset plate
#define FORD_RESET_Y 1
#define FORD_GOAL_X 4           // two BGT_SWITCH goal tiles (4,17) (5,17)
#define FORD_GOAL_Y 17
#define FORD_ENTRY_Y 6          // west-wall entrance rows 6..7
#define FORD_REGIONS 3

// Entity-centre pixel box no ordinary enemy may enter (enemy_try_step).
#define FORD_KEEP_X0 ((FORD_X0 - 1) * 8)
#define FORD_KEEP_Y0 (FORD_Y0 * 8)

extern u8 ford_a, ford_b;       // A raised rock; B turned rock to fords
extern u8 ford_resets;          // telemetry: resets this visit
extern u8 ford_blink;           // regions changed off-camera, not yet seen
extern u8 ford_offcam_cues;     // telemetry: off-camera rewrite cues
extern u8 ford_refusals;        // telemetry: refused presses

u8 ford_prepare(void) BANKED;
void ford_tick(void) BANKED;
void ford_reset(void) BANKED;

#endif

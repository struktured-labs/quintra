#ifndef QUINTRA_GAME_CRUX_ROOM_H
#define QUINTRA_GAME_CRUX_ROOM_H

#include <gb/gb.h>
#include "core/types.h"

// The Ember Crucible (#325): one authored combat-and-puzzle chamber in
// Ember Depths. It fills the south-east of the first free side cell, so the
// field's cardinal cross stays an open foyer and the chamber itself is
// optional. Built from the M1 Rime parts (Stone Jagger, Rime Pipes, reset
// plate, Pack RESET ROOM) plus the Runes of Virtue verbs from the
// 2026-11-19 puzzle-depth spec:
//   - switches that rewrite two block materials (cairn <-> crystal),
//   - an invincible roamer that a raised crystal can pen in, so it has to
//     be lured away first,
//   - a plate that seals the hall and spawns a pack, with a teleport pad
//     pair that skips it,
//   - a key whose pickup springs a wall trap and a second pack,
//   - a key door with the matching icon, holding the reward.
// Nothing here can softlock: the entrance never closes, every switch has a
// partner on the far side of what it shuts, and the reset plate or Pack
// RESET ROOM restores the entry state from anywhere.

#define CRUX_STAGE 2            // bosses_beaten: Ember Depths (stage 3)
#define CRUX_X0 12              // world tile of the chamber's top-left wall
#define CRUX_Y0 10
#define CRUX_W 18
#define CRUX_H 20

// Local cells (add CRUX_X0 / CRUX_Y0 for world tiles).
#define CRUX_LANE_Y     12      // Jagger lane rows 12..13
#define CRUX_HOME_X     3       // Jagger rest cell: on the lane crossing
#define CRUX_PEN_X      6       // crystal pen wall columns 6..7
#define CRUX_PLATE_X    1       // 2x2 entrance reset plate
#define CRUX_PLATE_Y    15
#define CRUX_PED_X      10      // 2x2 Rime Pipes pedestal, in the hall
#define CRUX_PED_Y      9
#define CRUX_KEY_X      1       // key rests on (1,1)..(2,2)
#define CRUX_KEY_Y      1
#define CRUX_DOOR_X     14      // key door cells (14,17) (14,18)
#define CRUX_DOOR_Y     17
#define CRUX_ENTRY_Y    17      // west-wall entrance rows 17..18

extern u8 crux_phase;           // 0: cairns raised, 1: crystals raised
extern u8 crux_gates;           // bit 0 hall gate shut, bit 1 vault shut
extern u8 crux_fight;           // 0 none, 1 plate pack, 2 key trap pack
extern u8 crux_done;            // packs already beaten this visit (bits)
extern u8 crux_key;             // 0 on its stand, 1 carried, 2 spent
extern u8 crux_kx, crux_ky;     // key OBJ world px, 0 hidden

u8 crux_prepare(void) BANKED;
void crux_tick(void) BANKED;
void crux_reset(void) BANKED;
// Repaint every cell whose tile no longer matches the puzzle state.
void crux_paint(u8 live) BANKED;
// The layout cell under a local tile; '#' outside the chamber.
char crux_cell(u8 lx, u8 ly) BANKED;

#endif

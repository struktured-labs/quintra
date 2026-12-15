#ifndef QUINTRA_GAME_PUZZLE_SPAWNER_H
#define QUINTRA_GAME_PUZZLE_SPAWNER_H

#include <gb/gb.h>
#include "core/types.h"

// Puzzle-room spawn sources (#1280). Tables in stat_curve.h.
//
// WRAM has no room to spare (scripts/check_rom_layout.py keeps a stack
// reserve), so the whole live state is two bytes: puzzle_spawner_state
// holds the source count (bits 6-7; 0 = none, or dormant) and each
// source's site index (bits 0-2 and 3-5) into the eight candidate cells
// for the room's layout (puzzle_spawner.c); puzzle_spawner_clock counts
// 4-frame steps to the next body, its bit 7 the next source's turn. A
// spawned body carries PUZZLE_SPAWN_TAG in its otherwise unused x_frac
// byte (entity_spawn zeroes it), so its kill can be told apart.
extern u8 puzzle_spawner_state;
extern u8 puzzle_spawner_clock;

#define PUZZLE_SPAWN_TAG 0xA5
#define PUZZLE_SPAWNER_N() ((u8)(puzzle_spawner_state >> 6))
#define PUZZLE_SPAWNER_SITE(i) \
    ((u8)((i) ? (puzzle_spawner_state >> 3) & 7 : puzzle_spawner_state & 7))
// After the puzzle pass and the room's entities: picks the sources and
// paints them in the room's tile stores (the room draw follows).
void puzzle_spawner_prepare(void) BANKED;
// Every room frame while a puzzle room is up (puzzle_update_player).
void puzzle_spawner_tick(void) BANKED;
// An ordinary (not elite, alpha or rare) kill's drop, for combat.c: a
// spawned body drops at most a coin; anything else tries the Antidote and
// then the ordinary roll. Here rather than in bank 3, which is at its floor.
void puzzle_spawner_kill_drop(u8 j, u8 eid) BANKED;
// 1 when room tile (x, y) is a live source: it draws in the door palette
// (room_render.c), apart from a Prism orb or a decorative crystal.
u8 puzzle_spawner_at(u8 x, u8 y) BANKED;

#endif

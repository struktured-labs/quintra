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
// (puzzle_spawner.c). A Prism chamber keeps its own burrows
// (prism_spawner.c): count 3 marks it, bits 0-5 name them.
// puzzle_spawner_clock counts
// 4-frame steps to the next body, its bit 7 the source that sends it. A
// spawned body carries PUZZLE_SPAWN_TAG in its otherwise unused x_frac
// byte (entity_spawn zeroes it), so its kill can be told apart.
extern u8 puzzle_spawner_state;
extern u8 puzzle_spawner_clock;

#define PUZZLE_SPAWN_TAG 0xA5
// A Colossus's summons share its drop rule (a coin at most) and no more.
#define SUMMON_COIN_TAG  0xA4
// A body from a puzzle's source. There is no end to them, so they pay no
// score and feed no Vampiric Sigil (combat.c), and they tick off camera too
// (entity.c): the sources stand beyond the first screen, and a body frozen
// there never came for the hero (#1771).
#define PUZZLE_SPAWNED(e) ((e)->x_frac == PUZZLE_SPAWN_TAG)
#define PUZZLE_SPAWNER_N() ((u8)(puzzle_spawner_state >> 6))
#define PUZZLE_SPAWNER_SITE(i) \
    ((u8)((i) ? (puzzle_spawner_state >> 3) & 7 : puzzle_spawner_state & 7))
// After the puzzle pass and the room's entities: picks the sources and
// paints them in the room's tile stores (the room draw follows).
void puzzle_spawner_prepare(void) BANKED;
// Every room frame while a puzzle room is up (puzzle_update_player).
void puzzle_spawner_tick(void) BANKED;
// 1 while no more bodies may come (puzzle_spawner_rules.c).
u8 puzzle_spawner_full(void) BANKED;
// An ordinary (not elite, alpha or rare) kill's drop, for combat.c: a
// spawned body drops at most a coin; anything else tries the Antidote and
// then the ordinary roll. Here rather than in bank 3, which is at its floor.
void puzzle_spawner_kill_drop(u8 j, u8 eid) BANKED;
// The room resume branch (closing the Pack, the map or a dialog): those
// screens may reuse VRAM bank 1, so put the source art back when a
// candidate site holds a live or dormant source (#1337).
void puzzle_spawner_resume_art(void) BANKED;
// For prism_spawner.c: send one stage enemy out beside the source at
// (x, y), 1 when it found room (dry: only ask, spawn nothing); and seal the source to a dormant tile.
u8 puzzle_spawner_send(u8 x, u8 y, u8 dry) BANKED;
void puzzle_spawner_seal(u8 x, u8 y) BANKED;

// #2102 (puzzle_spawner_rules.c, numbers in stat_curve.h), for both kinds of
// source. 1 while the stage's SPAWN_LIVE_CAP of their bodies is alive.
u8 puzzle_spawner_live_full(void) BANKED;
// Every clock step: 1 while the clock waits (switch work, a kill, or the
// part of a long period the clock byte cannot hold).
u8 puzzle_spawner_resting(void) BANKED;
// Make the clock wait at least this many 4-frame steps (switch work).
void puzzle_spawner_hold(u8 steps) BANKED;
// The clock steps until the next body (prism: a chamber's burrows). first:
// the room's first body, which also clears any rest left from another room.
u8 puzzle_spawner_period(u8 prism, u8 first) BANKED;
extern u8 puzzle_spawner_rest;

#endif

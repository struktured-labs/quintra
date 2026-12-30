#ifndef QUINTRA_GAME_PROCGEN_SPAWN_H
#define QUINTRA_GAME_PROCGEN_SPAWN_H

#include "core/types.h"

// Cold wide-field placement lives outside procgen's tight fixed bank.
void procgen_place_wide_enemies(u8 formation) BANKED;
// Puzzle fields additionally guarantee one guard in the arrival camera.
void procgen_place_visible_puzzle_guard(void) BANKED;
// Final terrain normalisation can close a false gap after population. Repair
// any body whose complete footprint is no longer open before the LCD returns.
void procgen_repair_enemy_spawns(void) BANKED;
// A body spawned mid-room (a Director wave, #1098) keeps its site when the
// whole body fits the room as it stands now, Dungeon Law walls included;
// otherwise it moves to the nearest clear cell. It is never dropped.
void procgen_settle_spawn(u8 idx) BANKED;
// The same, trying each ring's lower cells before its upper ones. The live
// Dungeon Law toggle uses it for a body its row-5 wall closed over: one tile
// up is the northeast side hall's alcove, which can open to the court only
// through an 8px slit (#2045); one tile down is the court's apron.
void procgen_settle_spawn_down(u8 idx) BANKED;
// Does live enemy idx's whole body fit where it stands, by its spawn rule?
// The live Dungeon Law toggle asks before and after it rewrites the room, and
// settles only the bodies the new wall closed over (#1147).
u8 procgen_spawn_clear(u8 idx) BANKED;
// After population, guarantee the tagged Warden / Bellwarden in its
// required dungeon cell, and the Sentinel / Bellwarden on an active
// Riftwild guard field, so a missed compact-plane spawn cannot soft-lock.
void procgen_ensure_required_warden(void) BANKED;

#endif

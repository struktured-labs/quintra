#ifndef QUINTRA_GAME_CACHE_COURT_H
#define QUINTRA_GAME_CACHE_COURT_H

#include <gb/gb.h>
#include "core/types.h"

// The Farfold Cache (#1820): the relic lies in one of the room's four corners,
// inside one of six framings. Both come from the run seed and the stage, never
// from the room's RNG stream, so nothing after the room shifts and the same
// run always meets the same room. Rust reference: quintra-procgen's
// cache_court.rs.
#define CACHE_COURT_EAST  1
#define CACHE_COURT_SOUTH 2
#define CACHE_COURT_NONE  0xFF

// This room's corner, or CACHE_COURT_NONE when it is not the cache. Only the
// 31x31 rooms set it: a compact room leaves it as it was.
extern u8 cache_court_corner;

// Write the framing over the finished 31x31 terrain, or clear the corner.
void cache_court_stamp(void) BANKED;
// Put relic `item` on its altar. Returns its entity, or 0xFF.
u8 cache_court_spawn_relic(u8 item) BANKED;
// Move any guard off the arriving hero.
void cache_court_clear_doorway(void) BANKED;

#endif

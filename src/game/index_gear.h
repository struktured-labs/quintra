#ifndef QUINTRA_INDEX_GEAR_H
#define QUINTRA_INDEX_GEAR_H
// Gear for a run that starts at a later stage through the Rift Index (#1925).
// run_init.c gives such a hero the hearts, stats and coins of the bosses
// skipped; this adds what a real run owns by then:
//   Waygear   exactly the pieces the skipped Wardens hold. Their fights are on
//             the way from stage to stage, so every real run has them
//   B tools   0 to 4 of the four, by the merchants passed (2 in 5 a stage)
//   relics    0 to 2 of the six merchant relics that change no stat
//   charges   1 to 3 Pack tools
//   Road Echo the companion, from 3 in 64 at stage 2 to 24 in 64 at stage 9
// Rolled from the run's seed on a stream of its own, so the same seed gives the
// same gear to every hero and no other roll moves. Never a weapon: that would
// change how a class plays. Never Blast Seed or Rift Lens: only Hollow has them.
#include <gb/gb.h>
#include "core/types.h"

void index_gear_grant(u8 cleared) BANKED;    // stages skipped, 0..8
// Once a pass of SCREEN_RUN_INIT: 1 while the page naming the gear is up. It
// leaves on A, B or START, or by itself.
u8 index_gear_tick(u8 pressed) BANKED;
// #1926: grant the skipped stages' gear, go to dungeon `to`, show the page.
void warp_travel(u8 to) BANKED;

#endif

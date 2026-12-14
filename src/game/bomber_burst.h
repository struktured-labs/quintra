#ifndef GAME_BOMBER_BURST_H
#define GAME_BOMBER_BURST_H

#include "core/types.h"

/* The Bomber's death detonation: a 4-way spark burst from slot j.
   Each spark carries the Bomber's own damage plus a stage step, so the
   burst gets past armour that grows through the run (see
   docs/superpowers/specs/2026-12-14-mid-sized-litter.md). */
u8 bomber_burst_damage(u8 base) BANKED;
void bomber_burst(u8 j) BANKED;

#endif

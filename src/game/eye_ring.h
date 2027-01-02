#ifndef GAME_EYE_RING_H
#define GAME_EYE_RING_H

#include "game/entity.h"

// The Watcher ring (#2099), eye_ring.c. eye_ring_tick runs each tick of the
// hunt's variant-1 body; cycle_idle is 1 while its own volley cycle rests.
// Returns 1 while the circle is up (the body holds still).
u8 eye_ring_tick(entity_t *e, u8 cycle_idle) BANKED;
extern u8 eye_ring_t, eye_ring_r, eye_ring_hits;
extern i16 eye_ring_x, eye_ring_y;

#endif

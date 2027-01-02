#ifndef QUINTRA_GAME_SEAL_ROUSE_H
#define QUINTRA_GAME_SEAL_ROUSE_H

#include "core/types.h"

// #2077: the hero pushed into a door a combat seal holds shut. `alive` is the
// room's hostile count (the one that keeps the seal). Says how many are left
// (FOES nn), and in a scrolling room with no hostile in view rouses up to
// SEAL_ROUSE_MAX bodies frozen out of sight: each moves into the view, onto
// floor the hero can walk to, so it comes to the fight. They still count and
// must still die; the seal is unchanged. Called on every pushing frame; acts
// at the door thud's 20-frame cadence.
#define SEAL_ROUSE_MAX 4
void seal_door_bump(u8 alive) BANKED;

#endif

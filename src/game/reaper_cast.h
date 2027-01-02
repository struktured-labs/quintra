#ifndef GAME_REAPER_CAST_H
#define GAME_REAPER_CAST_H

#include "game/entity.h"

// Releases the Reaper's announced mortal scythe and its two side wings.
void stage_reaper_release(entity_t *e) BANKED;
// #284 stage ramp: 0 for stages 1-3, 1 for 4-6, 2 for 7-9 and beyond.
u8 reaper_stage_tier(void) BANKED;
// The mortal scythe's damage rule on the hero (enemy_patrol.c): at most half
// max HP, floor one heart, lethal at one heart on Normal, never on Easy.
void reaper_mortal_apply(void) BANKED;

#endif

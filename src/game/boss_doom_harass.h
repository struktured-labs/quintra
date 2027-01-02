#ifndef QUINTRA_BOSS_DOOM_HARASS_H
#define QUINTRA_BOSS_DOOM_HARASS_H
// The Doom omen's harassment (#2083): telegraphed lane shots across the safe
// cell the hero holds, for every boss with a Doom Strike. boss_doom.c drives
// it; bosses need do nothing, except keep its shots (DOOM_HARASS_TAG in
// ai_data[5]) when they clear hostile shots during the omen.
#include <gb/gb.h>
#include "core/types.h"

#define DOOM_HARASS_TAG 0xDA

// A new omen: no lane pending.
void boss_doom_harass_reset(void) BANKED;
// Every omen tick: elapsed ticks since it began, ticks left before the strike.
void boss_doom_harass_tick(u8 elapsed, u8 left) BANKED;

#endif

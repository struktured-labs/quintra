#ifndef QUINTRA_AUDIO_FLOOR_SFX_H
#define QUINTRA_AUDIO_FLOOR_SFX_H
// The sound of a boss attack that leaves only part of the floor safe (#1903):
// a wind-up with its warning and a release when it strikes. One pair for every
// boss, in two sizes, so the player learns it once.
//
//   a patch, a band or a lane strikes, the rest is safe:
//     sfx_floor_wind()             the warning shows: three quick low pulses
//     sfx_floor_strike()           it strikes: a short boom
//   most of the floor strikes, the hero must find the safe part:
//     sfx_floor_wind_big(ticks)    low pulses climb and quicken for ticks
//     sfx_floor_strike_big()       a long boom
//   sfx_floor_stop()               it was called off: no strike
//
// boss_doom.c and boss_floor.c call these themselves: a Doom Strike or a patch
// needs nothing more from its boss.
//
// Call them once an attack, next to the picture, and the strike BEFORE the hero
// is hurt (SFX_HURT then plays on top of the boom). A second small wind-up
// within FLOOR_SMALL_FRAMES is the same attack and stays silent, and so is any
// small cue under a big wind-up.
//
// Safe at any time. A pulse waits while another sound holds CH1 (the Will cue,
// SFX_WEAK, a boss's roar), nothing plays over a fanfare, a boss's shout does
// not cover the strike it comes with, and the wind-up ends with the fight.
#include <gb/gb.h>
#include "core/types.h"

#define FLOOR_SMALL_FRAMES 20
#define FLOOR_BIG_HOLD     24    // frames a strike keeps its boom
#define FLOOR_SMALL_HOLD   10

void sfx_floor_wind(void) BANKED;
void sfx_floor_strike(void) BANKED;
void sfx_floor_wind_big(u8 ticks) BANKED;
void sfx_floor_strike_big(void) BANKED;
void sfx_floor_stop(void) BANKED;

// The boss's update (enemy_ai.c boss_tick) calls this while either is set, so a
// boss that is held holds its sound as well. sfx_floor_left: the wind-up's ticks
// to come; a boss with a countdown of its own writes it here.
extern u8 sfx_floor_left, sfx_floor_hold;
void sfx_floor_tick(void) BANKED;

#endif

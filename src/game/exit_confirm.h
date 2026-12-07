// #282: two A presses to leave the village or take a Riftwild stage gate.
#ifndef QUINTRA_GAME_EXIT_CONFIRM_H
#define QUINTRA_GAME_EXIT_CONFIRM_H

#include <gb/gb.h>
#include "core/types.h"

#define EXIT_CONFIRM_IDLE  0
#define EXIT_CONFIRM_SHOWN 1
#define EXIT_CONFIRM_ARMED 2

extern u8 exit_confirm_state;
extern u8 exit_confirm_skip;

// Each returns 1 while the hero must be held at the exit this frame.
u8 run_state_leave_town(void) BANKED;   // commits when it returns 0
u8 exit_confirm_portal(void) BANKED;
void exit_confirm_tick(void) BANKED;

#endif

// #282: two A presses to leave the village or take a Riftwild stage gate.
#ifndef QUINTRA_GAME_EXIT_CONFIRM_H
#define QUINTRA_GAME_EXIT_CONFIRM_H

#include <gb/gb.h>
#include "core/types.h"

#define EXIT_CONFIRM_IDLE  0
#define EXIT_CONFIRM_SHOWN 1
#define EXIT_CONFIRM_ARMED 2
#define EXIT_CONFIRM_MASK  0x03
// Set by confirm() each frame the hero stands on the exit; the tick clears
// it, and takes the prompt down when it was already clear (stepped off).
#define EXIT_CONFIRM_TOUCHED 0x80
#define EXIT_CONFIRM_PHASE() (exit_confirm_state & EXIT_CONFIRM_MASK)

// Test hook: bit 1 of attract_mute (always 0 in play) lets exits commit on
// contact. The PyBoy sitecustomize and the mGBA state builder set it so
// scripted routes do not stop on the prompt. WRAM sits at its stack floor,
// so this rides an existing byte instead of owning one.
#define ATTRACT_MUTE_EXIT_SKIP 0x02

extern u8 exit_confirm_state;

// Each returns 1 while the hero must be held at the exit this frame.
u8 run_state_leave_town(void) BANKED;   // commits when it returns 0
u8 exit_confirm_portal(void) BANKED;
u8 exit_confirm_rift(u8 stage, u8 back) BANKED;
void exit_confirm_tick(void) BANKED;

#endif

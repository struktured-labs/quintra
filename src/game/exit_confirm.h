// Leaving the village or entering a stage asks first (#282).
//
// Walking onto the village's north gate or a waking Riftwild arch shows a
// destination prompt on the window rows under the HUD instead of committing.
// The first A arms it, the second A leaves. Any other press, or stepping off
// the exit, dismisses it; the prompt returns only after stepping back on.
#ifndef QUINTRA_GAME_EXIT_CONFIRM_H
#define QUINTRA_GAME_EXIT_CONFIRM_H

#include <gb/gb.h>
#include "core/types.h"

// exit_confirm bits 0..1: state. Bit 3: the exit is a Riftwild arch.
// Bit 7: the hero stood on the exit this tick.
#define EC_SHOWN     1
#define EC_ARMED     2
#define EC_DISMISSED 3
#define EC_STATE     0x03
#define EC_PORTAL    0x08
#define EC_SEEN      0x80
#define WY_HUD       136   // the HUD alone on the window's row 0

// hud_init clears it, since the prompt borrows the HUD's window.
// hud_tick_notice runs before the exits each room tick: an exit not touched
// on the previous tick means the hero stepped off, and the prompt closes.
extern u8 exit_confirm;

// The arrival square's north gate, the village's only way on (its east and
// west gates are its own market and forge quarter). 0 holds the hero at the
// gate; 1 means confirmed, and the run has entered the next dungeon.
u8 exit_confirm_door(void) BANKED;
// Portal tile under the feet. 0xFF: an arch holds the hero at its prompt.
// Otherwise the portal is taken (room_counter or world_screen now names the
// destination) and the result says whether it was taken from the Riftwild.
u8 exit_confirm_portal(u8 tx, u8 ty) BANKED;

#endif

#ifndef QUINTRA_CREDITS_H
#define QUINTRA_CREDITS_H
// Credits roll after the animated ending (#1277). Bank 42.
#include <gb/gb.h>
#include "core/types.h"

// Takes over the screen from the ending (calls ending_stop()).
void credits_start(void) BANKED;
// One frame. Returns 1 when the roll is done or START skipped it.
u8 credits_step(u8 keys, u8 pressed) BANKED;
// Resets the scroll before the results page draws.
void credits_stop(void) BANKED;

#endif

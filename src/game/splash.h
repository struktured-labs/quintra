#ifndef QUINTRA_SPLASH_H
#define QUINTRA_SPLASH_H
// Studio splash at power-on (#1277). Bank 41.
#include <gb/gb.h>
#include "core/types.h"

#define SPLASH_FRAMES 120u     // about 2 s at 60 Hz
#define SPLASH_DONE   0xFFu    // splash_t once the splash has ended

// Draws the splash (LCD briefly off) and starts its clock.
void splash_begin(void) BANKED;
// One frame. Returns 1 when it has ended or A/B skipped it (intro.c takes
// START to the title itself).
u8 splash_step(u8 pressed) BANKED;

#endif

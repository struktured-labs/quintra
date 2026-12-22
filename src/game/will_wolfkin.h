#ifndef QUINTRA_GAME_WILL_WOLFKIN_H
#define QUINTRA_GAME_WILL_WOLFKIN_H

#include <gb/gb.h>
#include "core/types.h"

// What will_maxfx.c does for the tick just drawn (#1682).
#define WILL_WOLFKIN_SHEAR 1   // the crescent shears: hits, wash, voices
#define WILL_WOLFKIN_CLEAR 2   // take the shear's wash off
#define WILL_WOLFKIN_OVER  3   // the art has run out

// One combat tick of the art: tiles, palettes and the four cells of
// will_maxfx_oam (parked by the caller). Returns a WILL_WOLFKIN_* or 0.
u8 will_wolfkin_tick(u8 t) BANKED;
// L4's lingering scars, after the entity pass of each build.
void will_wolfkin_draw_scars(void) BANKED;

#endif

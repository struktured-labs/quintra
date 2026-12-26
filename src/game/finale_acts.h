#ifndef QUINTRA_FINALE_ACTS_H
#define QUINTRA_FINALE_ACTS_H
#include <gb/gb.h>
#include "game/entity.h"
// The Unnamer's curtains between World Collapses. Returns 1 when it fired and
// set the volley cadence; 0 hands the beat to the base volley.
u8 finale_volley(entity_t *e) BANKED;
// The nearest of 32 shot angles (0 up, 8 right) along (dx, dy).
u8 aim32(i16 dx, i16 dy) BANKED;
// Ends the stream and every hostile shot (the Doom Strike's omen).
void finale_quiet(void) BANKED;
#endif

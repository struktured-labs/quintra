#ifndef QUINTRA_HEXA_BROOD_ART_H
#define QUINTRA_HEXA_BROOD_ART_H
/* #1300: the broods' own 8x8 idle and hurt tiles (game/hexa_brood_art.c). */
#include "core/types.h"
#include "game/entity.h"

#define HEXA_BROOD_LOOKS 5
// Boss ticks (about frames) the hurt face shows after a brood loses HP.
#define HEXA_BROOD_HURT_FRAMES 16

extern const u8 hexa_brood_tile_idle[HEXA_BROOD_LOOKS];
extern const u8 hexa_brood_tile_hurt[HEXA_BROOD_LOOKS];

void hexa_brood_dress(u8 idx, u8 limb) BANKED;   // idx: the brood's entity index
void hexa_brood_look(u8 idx, u8 limb) BANKED;

#endif

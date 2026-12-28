#ifndef QUINTRA_DOOM_TILES_H
#define QUINTRA_DOOM_TILES_H
// The Doom Strike's moving tiles (#1906), for boss_doom.c. Only tile art is
// written, never the map: a frame is 16 bytes a tile however big the area.
// Hexa's sanctum draws its own floor and marks and uses none of this.
#include <gb/gb.h>
#include "core/types.h"

// BG tiles in VRAM bank 1, blank in every Colossus arena: the safe cells'
// ward, two of them half a cycle apart, laid as a checkerboard.
#define DOOM_WARD_TILE 36u

// Colour 3 of the safe cells, the same at every step.
#define CALM_TOP BGR555(27, 31, 31)

// `age`: ticks since the omen began.
// The safe cells' colours into c[4], and their tiles' frame: a step every 8.
void doom_tiles_calm(u16 *c, u8 age) BANKED;
// The danger floor's flare over its amber c[4] (colour 3 untouched), and its
// bars a pixel further: a step every 4.
void doom_tiles_glow(u16 *c, u8 age) BANKED;
void doom_tiles_floor(void) BANKED;      // the arena's plain floor again
#endif

#ifndef QUINTRA_GAME_UNNAMER_SKY_H
#define QUINTRA_GAME_UNNAMER_SKY_H
// The Unnamer unmakes his room (#1910): the floor turns to a night sky. It
// stays safe ground; only marked squares hurt. Spec:
// docs/superpowers/specs/2026-12-28-unnamer-sky.md
#include <gb/gb.h>
#include "core/types.h"

// 64 BG tiles in VRAM bank 1, free in his arena: 8x8 of them, repeated.
// Clear of the Doom's wards (DOOM_WARD_TILE 36, 37).
#define SKY_TILE   40u
#define SKY_TILES  64u
#define SKY_OFF    0xFF

extern u8 sky_room;              // the arena whose floor this is, or SKY_OFF

// Every room build turns it off (room_apply_world_arena, the sanctum), and his
// own tick starts it: the last arena is always the same room number, so a
// second fight there cannot be told from the first by that.
void unnamer_sky_begin(void) BANKED;
// Once a drawn frame while sky_room is set (room_draw_overlays).
void unnamer_sky_draw(void) BANKED;
// 1 while he is dead and his floor is still coming back: the victory card
// waits for it, for at most SKY_HOLD ticks. The hero cannot be hurt.
#define SKY_HOLD 250u
u8 unnamer_sky_returning(void) BANKED;

#endif

// Riftwild hidden mini dungeons (#1274): one seeded fairy ring per region.
// A Morningstar swung by a hero standing inside the ring opens a stair in
// its heart to three compact rooms (entry, trial, reward) on world_screen
// 51..53. See docs/superpowers/specs/2026-12-15-riftwild-fairy-ring.md.
#ifndef QUINTRA_GAME_RIFTWILD_HIDDEN_H
#define QUINTRA_GAME_RIFTWILD_HIDDEN_H

#include <gb/gb.h>
#include "core/types.h"

#define RIFT_HIDDEN_SCREEN_BASE 51
#define RIFT_RING_ROOMS         3
#define RIFT_HIDDEN_SCREEN_END  (RIFT_HIDDEN_SCREEN_BASE + RIFT_RING_ROOMS)
// riftwild_den_armed bit: the current field or room needs riftwild_hidden_tick.
#define RIFT_HIDDEN_ARMED       0x04
// The fairy-ring set piece (riftwild_setpiece.c piece 9): 7x7, heart at +3.
#define RIFT_RING_PIECE         9
#define RIFT_RING_SIZE          7

// This region's ring field (an ordinary field), or 0xFF.
u8 riftwild_ring_field(void) BANKED;
// Field post-pass, after riftwild_den_stamp_field: an opened ring keeps its
// stair, and the ring field arms the per-frame tick.
void riftwild_ring_stamp_field(void) BANKED;
// A Morningstar swing has just started (secondary_heavy_fire).
void riftwild_ring_swing(void) BANKED;
// Echo Chime rung (riftwild_secret_chime).
void riftwild_ring_chime(void) BANKED;
// Per-frame while RIFT_HIDDEN_ARMED (riftwild_den_tick).
void riftwild_hidden_tick(void) BANKED;
// Room transaction for world_screen 51..53.
void riftwild_hidden_build_room(void) BANKED;

#endif

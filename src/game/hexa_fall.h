// Hexa Dragmar's death beat (#1300, #1306's parts art).
#ifndef QUINTRA_GAME_HEXA_FALL_H
#define QUINTRA_GAME_HEXA_FALL_H

#include <gb/gb.h>
#include "core/types.h"
#include "game/boss_rush.h"

// Frames into the beat; 0 when none runs. While it runs the room holds the
// victory card and the Pack and map buttons, and the sanctum keeps its
// palettes and camera (hexa_draw.c).
extern u8 hexa_fall_t;
#define HEXA_FALL_HEAD0  16   // a head still standing breaks from here on
#define HEXA_FALL_GAP    22   // frames between heads
#define HEXA_FALL_KO     30   // frames until it drops off
#define HEXA_FALL_DEBRIS 20   // frames a popped head's debris flies
#define HEXA_FALL_DARK   (HEXA_FALL_HEAD0 + 5 * HEXA_FALL_GAP + HEXA_FALL_KO)   // the heart
#define HEXA_FALL_END    (HEXA_FALL_DARK + HEXA_FALL_DEBRIS + 2)
// One head's debris flies at a time: OBJ 3 holds its colours.
typedef char hexa_fall_one_debris[(HEXA_FALL_DEBRIS <= HEXA_FALL_GAP) ? 1 : -1];
typedef char hexa_fall_fits_u8[(HEXA_FALL_END < 255) ? 1 : -1];
// Boss Rush moves on RUSH_POST_KILL_FRAMES after the kill; the beat must have
// handed the sanctum back by then (it ends 2 frames before, at the latest).
typedef char hexa_fall_before_rush[(HEXA_FALL_END + 2 <= RUSH_POST_KILL_FRAMES) ? 1 : -1];

// Head h breaks (#1818): step 1, 2, ... a tick each, until it returns 1.
u8 hexa_fall_break(u8 h, u8 step) BANKED;
// A broken head, whole, at once: the sanctum was painted over it.
void hexa_fall_restamp(u8 h) BANKED;
// The attribute a broken head's art has at sanctum cell (x, y), 0xFF if none.
u8 hexa_fall_attr(u8 x, u8 y) BANKED;

#define DEBRIS_TILE 22   // hexa_brood_tile_idle[0], the wolf pup's
#define DEBRIS_PAL 3

// The heart has died (combat.c's Colossus kill).
void hexa_fall_start(void) BANKED;
// Once a room tick while hexa_fall_t: the next frame of the beat.
void hexa_fall_tick(void) BANKED;
// The debris into OAM from `oam` up to `end`; returns the next free slot.
u8 hexa_fall_draw(u8 oam, u8 end) BANKED;

#endif

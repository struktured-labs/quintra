// The stage BG palettes (#1465): [floor, wall, crystal, door] x 4 colours,
// BGR555, per stage. They lived in bank 0 (288 B) with one reader, room.c;
// src/game/stage_pal.c now holds them in bank 15 and copies a stage's set out.
#ifndef QUINTRA_GAME_STAGE_PAL_H
#define QUINTRA_GAME_STAGE_PAL_H

#include <gb/gb.h>
#include "core/types.h"

// Copy stage `stage`'s four palettes (floor, wall, crystal, door) into dst.
void stage_pal_get(u8 stage, u16 dst[4][4]) BANKED;
// Copy one of them (0 floor, 1 wall, 2 crystal, 3 door): for callers whose
// frame stays live across many calls (room_tick), where 32 B would linger.
void stage_pal_get_row(u8 stage, u8 row, u16 dst[4]) BANKED;

#endif

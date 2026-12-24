// The Boss Rush build screen (#1708, #1727): VESSEL and STATS side by side,
// STARTING KIT, then the OPTIONS rows the player can change.
//
// boss_rush.c (bank 39) owns the rush, the names and what each option row
// means; this module (bank 55) owns the tiles, colours and sprites. Text comes
// in as RAM buffers of capitals, digits and spaces: a string in the caller's
// bank is not mapped here.
#ifndef QUINTRA_GAME_RUSH_BUILD_H
#define QUINTRA_GAME_RUSH_BUILD_H

#include <gb/gb.h>
#include "core/types.h"

#define RUSH_BUILD_NAME_X    1u    // hero name, eight cells
#define RUSH_BUILD_NAME_Y    4u
#define RUSH_BUILD_KIT_X     5u    // four kit rows from here
#define RUSH_BUILD_KIT_Y     7u
#define RUSH_KIT_ROWS        4u
#define RUSH_KIT_NONE     0xFFu
#define RUSH_BUILD_OPT_Y    13u    // first option row
#define RUSH_OPT_VISIBLE     3u    // rows the panel shows at once
#define RUSH_OPT_LABEL       4u    // label cells, then the value's
#define RUSH_OPT_VALUE      11u
#define RUSH_BUILD_NOTE_X    3u    // seed or gift count, on the panel's edge
#define RUSH_BUILD_NOTE_Y   16u
#define RUSH_BUILD_HINT_Y   17u

// Behind the palette veil: every cell's colour, the frames and the fixed
// text.
void rush_build_dress(void) BANKED;
// The live hero: stats, kit marks, portrait and icons. kit[0] is the A
// weapon (class id for the starter, else rush card id), then the B tool and
// relics. Safe with the LCD on, with the page's sprites parked by the caller.
void rush_build_hero(const u8 *kit) BANKED;
// `text` at (x, y), from a RAM buffer.
void rush_build_text(u8 x, u8 y, const char *text) BANKED;
// Panel line `line` (0..RUSH_OPT_VISIBLE - 1): RUSH_OPT_LABEL + RUSH_OPT_VALUE
// characters. The lit row carries the cursor and the < > arrows.
void rush_build_option(u8 line, const char *text, u8 lit) BANKED;

#endif

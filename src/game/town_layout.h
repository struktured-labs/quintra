#ifndef QUINTRA_TOWN_LAYOUT_H
#define QUINTRA_TOWN_LAYOUT_H

#include "core/types.h"

// #1533: each village is a 3x3 grid of screens; #1534: room 63 and
// room 136 have their own tables. world_return_screen holds
// the screen id while in a village (TOWN_ARRIVAL 0, TOWN_MARKET 1,
// TOWN_QUARTER 2 keep their ids; 3..8 are the new streets). The tables
// live in bank 52 (town_layout.c); nothing here costs WRAM.
#define TOWN_SCREENS   9
#define TOWN_GRID_W    3
#define TOWN_GATE      0xFE   // town_link: the arrival's north gate
#define TOWN_NO_LINK   0xFF   // town_link: a fence, no door

// Paint the current village screen's terrain into room_tilemap.
void town_paint_terrain(void) BANKED;
// The townsfolk of the new streets (screens 3..8); the services of
// arrival, market and quarter stay in procgen.c.
void town_spawn_folk(void) BANKED;
// Duskwild (#1535): the counterpart's only spawn, its unclaimed reward.
void town_spawn_duskwild(void) BANKED;
// Leave the current screen through dir: moves world_return_screen to the
// neighbouring screen and returns 1, or returns 0 at the north gate.
u8 town_step(u8 dir) BANKED;
// Compass: a screen's grid cell (row * 3 + column), its neighbour through
// dir (TOWN_GATE, TOWN_NO_LINK, or a screen), and its map icon.
u8 town_cell(u8 screen) BANKED;
u8 town_link(u8 screen, u8 dir) BANKED;
u8 town_icon(u8 screen) BANKED;
// Draw the current screen's area label (the civic row through
// tiles_draw_area_label, the streets from bank 52's own names).
void town_draw_area_label(void) BANKED;
// Dialog of every town resident (titles and both pages). The Bellkeeper's
// kind doubles as the streets' visual-only townsfolk: topic 0 is the
// arrival Bellkeeper, topics 1..7 room 63's townsfolk, 8..14 room 136's.
void town_dialog_title(u8 kind, u8 topic) BANKED;
void town_dialog_lines(u8 kind, u8 topic, u8 page) BANKED;

#endif

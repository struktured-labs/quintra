#ifndef QUINTRA_GAME_MAP_FRAME_H
#define QUINTRA_GAME_MAP_FRAME_H
#include "core/types.h"

// Dungeon Compass framing (#328). The 6x5 layout sits at a seed-and-stage
// offset inside a 9x8 frame of blank cells, and the 6x5 screen is a window
// on that frame that follows the hero. A blank cell is therefore either an
// unexplored room or no room at all, and where the hero sits on screen says
// nothing about how close the dungeon's edge is.
#define MAP_FRAME_PAD  3   // spare frame columns and rows; offsets are 0..3
#define MAP_VIEW_LEAD  2   // view cells west and north of the hero

// Tile shift from a cell's old fixed screen position to where it is drawn
// now (two's complement; a multiple of 3). A node is on screen when its
// shifted x is <= MAP_VIEW_MAX_X and its shifted y is <= MAP_VIEW_MAX_Y.
extern u8 map_view_dx;
extern u8 map_view_dy;
// Frame row of the layout's top row (0..MAP_FRAME_PAD). Depth marks count
// frame rows, so a "1" does not mean the dungeon's top row.
extern u8 map_frame_oy;
#define MAP_VIEW_MAX_X 16
#define MAP_VIEW_MAX_Y 14

// Draw the dungeon Compass grid, legend and Law key at the current shift.
// map_enter derives the shift first, from the run seed, stage and hero
// cell, every time the Compass opens; nothing is saved.
void map_draw_dungeon_grid(void) BANKED;

#endif

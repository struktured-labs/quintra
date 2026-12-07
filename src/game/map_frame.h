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

// Scrolling (#436). The view origin is a signed frame cell, free to leave
// the frame (cells there are simply blank). The d-pad moves it one cell at
// a time inside limits worked out from KNOWN cells only (the hero, the !
// goal, the boss hint and every seen room) plus a one-cell margin, so how
// far the view scrolls says nothing about rooms not yet found or where the
// dungeon ends. The opening view is the #328 hero lead, moved only to bring
// the ! on screen (both always fit), and the limits include it. An
// off-screen ! leaves a small ! on the screen edge facing it.
#define MAP_VIEW_W       6   // cells across the screen window
#define MAP_VIEW_H       5   // cells down
#define MAP_SCROLL_MARGIN 1
extern i8 map_view_vx;       // view origin, frame cells
extern i8 map_view_vy;
extern i8 map_view_lo_x, map_view_hi_x, map_view_lo_y, map_view_hi_y;
extern u8 map_frame_ox;      // layout column offset in the frame
extern u8 map_view_goal;     // the ! cell when the Compass opened
extern u8 map_view_here;     // the hero's cell when the Compass opened
extern u8 map_goal_mark_x;   // edge ! tile position, 0xFF = goal on screen
extern u8 map_goal_mark_y;
// From map_enter: layout offset in the frame (0..MAP_FRAME_PAD each).
void map_view_init(u8 ox, u8 oy) BANKED;
// From map_tick: d-pad scroll; redraws the grid and returns 1 when moved.
u8 map_view_scroll(u8 pressed) BANKED;
// The ! cell (director goal, or the Law altar first); 0xFF when none.
u8 map_goal_cell(void) BANKED;
// Grid draw: the ! node's shifted tile position; off screen, mark the edge.
void map_goal_edge_mark(u8 x, u8 y) BANKED;

// Draw the dungeon Compass grid, legend and Law key at the current shift.
// map_enter derives the shift first, from the run seed, stage and hero
// cell, every time the Compass opens; nothing is saved.
void map_draw_dungeon_grid(void) BANKED;

#endif

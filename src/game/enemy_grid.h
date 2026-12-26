#ifndef QUINTRA_ENEMY_GRID_H
#define QUINTRA_ENEMY_GRID_H
#include <gb/gb.h>
#include "core/types.h"

// 1 if every map cell under the box (x + 1, y + 1) .. (x + ext_x, y + ext_y)
// can be walked (room_tile_walkable). The box is inside the world, x and y at
// least 8. enemy_try_step's own test for a body that is not a ground walker,
// and the hero's quick yes (room_step.c), whose y - 1 may wrap from row 0.
u8 enemy_grid_clear(u8 x, u8 y, u8 ext_x, u8 ext_y) BANKED;

#endif

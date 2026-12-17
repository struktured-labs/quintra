// Shared helpers of the timed floor hazards (#1371): magma swells
// (trap_magma.c, #1374), spike wheels (trap_wheel.c, #1376) and thorn
// blooms (trap_thorn.c, #1383). All three files are pinned to bank 44, so
// these are plain same-bank calls: never call them from another bank.
#ifndef QUINTRA_GAME_TRAP_FLOOR_H
#define QUINTRA_GAME_TRAP_FLOOR_H

#include "core/types.h"

// World size in tiles.
#define tf_world_w ((u8)(room_world_width >> 3))
#define tf_world_h ((u8)(room_world_height >> 3))

u8 tf_tile_at(u8 x, u8 y);
// Writes the room's backing store only; the caller repaints the BG map.
void tf_set_raw(u8 x, u8 y, u8 tile);
// One cell's tile and attribute into the BG map (inside VBlank).
void tf_draw_cell(u8 x, u8 y, u8 tile, u8 attr);
u8 tf_plain_floor(u8 t);
// The Ambient Law altar's cells (large rooms), which it rewrites.
u8 tf_law_cell(u8 x, u8 y);
// A door, or a border pillar (a sealed door), in the clamped window.
u8 tf_door_near(i8 x0, i8 y0, i8 x1, i8 y1);
// A live enemy's 16x16 box touches tiles x0..x1, y0..y1.
u8 tf_enemy_near(u8 x0, u8 y0, u8 x1, u8 y1);
// The hero's feet are within margin tiles of x0..x1, y0..y1.
u8 tf_hero_within(u8 x0, u8 y0, u8 x1, u8 y1, u8 margin);
// dmg half-hearts, i-frames, a stumble to safe floor; 1 when it killed.
u8 tf_hurt(u8 dmg, u8 iframes);
// A square of plain floor reaching r tiles out round a 2x2 centre (8x8 at
// r = 3), clear of doors, the hero and spawns (trap_wheel.c): the wheel's
// sweep and the thorn bloom's reach.
u8 tf_find_sweep(u8 s, u8 r, u8 *hx, u8 *hy);
void tf_clear_sweep(u8 hx, u8 hy, u8 r, u8 hub);

// The spike wheel (trap_wheel.c), reached through trap_magma.c.
void trap_wheel_prepare(u8 stage) BANKED;
u8 trap_wheel_tick(u8 feet_tile) BANKED;

// The thorn bloom (trap_thorn.c, #1383), reached the same way. theme is
// the stage theme, bosses_beaten % 9 (the post-win descent cycles them).
void trap_thorn_prepare(u8 theme) BANKED;
u8 trap_thorn_tick(u8 feet_tile) BANKED;

#endif

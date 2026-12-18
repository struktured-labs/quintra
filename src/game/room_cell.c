#pragma bank 48   /* banks 1-31 are full (CLAUDE.md); room_render.c's bank 6 too */
#include <gb/gb.h>
#include "core/types.h"
#include "game/room.h"
#include "render/tiles.h"

// The floor a painted cell goes back to (the Ember fire pools, #1480's
// Kiln King). WRAM sits at the stack floor, so nothing keeps a VRAM copy:
// the cell is rebuilt as the room draw made it. Columns 0..19 come from
// room_tilemap (room_render_cell). Columns 20..28 of a wide Colossus arena
// are the far chamber that tiles_prepare_crystal_wide_arena
// (render/tiles_colossus.c) draws, whose floor, inlays and walls this
// repeats; its body silhouette shows only in stage 2, which paints no floor.
void room_floor_cell(u8 x, u8 y, u8 *tile, u8 *attr) BANKED {
    u8 t;
    if (x < ROOM_W) {
        room_render_cell(x, y, tile, attr);
        return;
    }
    t = (y == 0 || y == ROOM_H - 1 || x >= 27) ? BGT_WALL
        : ((y == 2 || y == 14) && (x == 21 || x == 25)) ? BGT_FLOOR2
        : ((y == 1 || y == 15) && x == 23) ? BGT_FLOOR3 : BGT_FLOOR;
    *tile = t;
    *attr = t == BGT_WALL ? BGPAL_WALL : BGPAL_FLOOR;
}

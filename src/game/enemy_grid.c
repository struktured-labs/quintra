#pragma bank 57   /* pinned: enemy_ai.c's bank has no room, and 63 is nearly full */
// #1843: where a floating or wide body may stand, by map cell.
//
// enemy_try_step asked room_tile_at_px and room_tile_walkable at up to nine
// points, 13 px corner to corner with the midpoints between: 4,500 clocks a
// step in Briar Crown's room, two or three steps a pass. The points are at most
// 7 px apart, so they touch every cell the box touches and no other, and both
// helpers answer from the cell alone. So: the cells, row by row, from a table.
// Same answer (scripts/test_enemy_grid.py asks both about every place).
#include <gb/gb.h>

#include "core/types.h"
#include "game/enemy_grid.h"
#include "game/room.h"
#include "render/tiles.h"

// room_tile_walkable (room_world.c), tile by tile.
#define W(t) ((t) == BGT_FLOOR || (t) == BGT_DOOR || (t) == HUD_COIN \
    || ((t) >= HUD_DIGIT_0 && (t) <= BGT_FLOOR3) \
    || (t) == BGT_RUBBLE || (t) == BGT_SPIKES \
    || ((t) >= BGT_WHEEL_BALL && (t) <= BGT_WHEEL_SHADOW) \
    || ((t) >= BGT_SWITCH && (t) <= BGT_PATH) \
    || ((t) >= BGT_NOTE_0 && (t) <= BGT_SPAWN_DORMANT) \
    || ((t) >= HEXA_BG_TILE && (t) < BGT_COLOSSUS_VOID) \
    || ((t) >= BGT_COLOSSUS_VOID && (t) <= BGT_COLOSSUS_HORN) \
    || (t) == BGT_WILD_FLOWER \
    || ((t) >= BGT_WILD_MUD && (t) <= BGT_WILD_SNOW))
#define W8(t) W(t), W(t + 1), W(t + 2), W(t + 3), W(t + 4), W(t + 5), W(t + 6), W(t + 7)
const u8 enemy_grid_walk[128] = {
    W8(0), W8(8), W8(16), W8(24), W8(32), W8(40), W8(48), W8(56),
    W8(64), W8(72), W8(80), W8(88), W8(96), W8(104), W8(112), W8(120)
};

// A court or a Riftwild field: every row is stored, the first 17 in two pieces
// (room_tile_at_wide). A lookup a cell was a far call each, and ground monsters
// ask this for every step. On its own, so the usual way below keeps its registers.
static u8 wide_clear(u8 c0, u8 c1, u8 r, u8 r1) {
    const u8 *p;
    u8 c;
    do {
        if (r >= ROOM_H) p = &room_world_bottom[r - ROOM_H][c0];
        else if (c0 >= ROOM_W) p = &room_world_extension[r][c0 - ROOM_W];
        else p = &room_tilemap[r][c0];
        for (c = c0; ; ) {
            if (!enemy_grid_walk[*p++ & 0x7F]) return 0;
            if (c++ == c1) break;
            if (c == ROOM_W && r < ROOM_H) p = room_world_extension[r];
        }
    } while (r++ != r1);
    return 1;
}

u8 enemy_grid_clear(u8 x, u8 y, u8 ext_x, u8 ext_y) BANKED {
    u8 c0 = (u8)(x + 1) >> 3, c1 = (u8)(x + ext_x) >> 3;
    u8 r = (u8)(y + 1) >> 3, r1 = (u8)(y + ext_y) >> 3;
    u8 c, n;
    const u8 *p;
    if (c1 >= ROOM_W || r1 >= ROOM_H) {
        // Off the 20x17 map. A Colossus arena's columns 20..26 are open floor
        // away from its top and bottom walls (room_tile_at_px), so only what
        // is on the map is left to ask.
        if (r && r1 < ROOM_H - 1 && c1 < ROOM_COLOSSUS_W_TILES - 1
                && room_world_height <= ROOM_VIEW_H_PX && room_world_width > ROOM_VIEW_W_PX) {
            if (c0 >= ROOM_W) return 1;
            c1 = ROOM_W - 1;
        } else if (room_world_height > ROOM_VIEW_H_PX && r1 < ROOM_WIDE_H_TILES
                && c1 < ROOM_WIDE_W_TILES && (c1 < ROOM_W || room_world_width > ROOM_VIEW_W_PX)) {
            return wide_clear(c0, c1, r, r1);
        } else {
            for (; r <= r1; ++r)
                for (c = c0; c <= c1; ++c)
                    if (!enemy_grid_walk[room_tile_at_px((i16)c << 3, (i16)r << 3) & 0x7F]) return 0;
            return 1;
        }
    }
    p = &room_tilemap[r][c0];
    n = (u8)(c1 - c0);
    r1 -= r;
    do {
        // Bit 7 is the generator's reachability scratch.
        if (!enemy_grid_walk[p[0] & 0x7F]) return 0;
        if (n) {
            if (!enemy_grid_walk[p[1] & 0x7F]) return 0;
            if (n > 1 && !enemy_grid_walk[p[2] & 0x7F]) return 0;
        }
        p += ROOM_W;
    } while (r1--);
    return 1;
}

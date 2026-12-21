#pragma bank 55
#include <gb/gb.h>
#include <gb/cgb.h>
#include "audio/sfx.h"
#include "game/entity.h"
#include "game/player.h"
#include "game/puzzle.h"
#include "game/room.h"
#include "render/tiles.h"

static void paint(u8 x, u8 y, u8 tile, u8 attr) {
    room_tilemap[y][x] = tile;
    VBK_REG = 0;
    set_bkg_tiles(ROOM_BG_MAP_X(x), ROOM_BG_MAP_Y(y), 1, 1, &tile);
    VBK_REG = 1;
    set_bkg_tiles(ROOM_BG_MAP_X(x), ROOM_BG_MAP_Y(y), 1, 1, &attr);
    VBK_REG = 0;
}

// Retint exposed pebbles after a shove redraw or a return from the pack.
// The tile itself stays walkable, including while half covered.
void push_seal_hint(const u8 *route) BANKED {
    u8 i, x, y, attr = BGPAL_CRYSTAL;
    VBK_REG = 1;
    for (i = 0; i < 4; ++i) {
        x = route[2] + (i & 1);
        y = route[3] + (i >> 1);
        if (room_tilemap[y][x] == BGT_FLOOR3)
            set_bkg_tiles(ROOM_BG_MAP_X(x), ROOM_BG_MAP_Y(y), 1, 1, &attr);
    }
    VBK_REG = 0;
}

static u8 distance(u8 a, u8 b) { return a > b ? a - b : b - a; }

// The floor apron extends three tiles beyond the starting block on all
// sides. Move anyone in its footprint clear before the stone rematerializes.
static void clear_start(u8 x, u8 y) {
    i16 px = x * 8, py = y * 8;
    u8 i;
    if (player.x > px - 16 && player.x < px + 16 &&
        player.y > py - 16 && player.y < py + 16) {
        player.x = px;
        player.y = py + 16;
    }
    for (i = 0; i < MAX_ENTITIES; ++i) {
        entity_t *e = &entities[i];
        if ((e->flags & EF_ACTIVE) && e->type == ENT_ENEMY &&
            e->x > px - 16 && e->x < px + 16 &&
            e->y > py - 16 && e->y < py + 16) {
            e->x = px;
            e->y = py - 16;
        }
    }
}

// State shares the five bytes used for rune order in a different puzzle.
// Start, marked elbow, then the number of correct shoves so far.
u8 push_seal_step(u8 *route, u8 *bx, u8 *by) BANKED {
    static const u8 stone[] = {BGT_BLOCK, BGT_BLOCK_TR, BGT_BLOCK_BL, BGT_BLOCK_BR};
    static const u8 phrase[][6] = {
        {0, 1, 2, 3}, {0, 1, 2, 4, 3}, {0, 1, 2, 3, 4, 3}
    };
    u8 x = *bx, y = *by, nx = x, ny = y, i, pitch;
    u8 sx = room_socket_x, sy = room_socket_y;
    u8 horizontal = route[3] == route[1] ? x != sx : y == sy;
    u8 length = distance(route[0], sx) + distance(route[1], sy);
    if (room_tilemap[y][x + 1] == BGT_BLOCK) ++nx;
    else if (room_tilemap[y][x - 1] == BGT_BLOCK) --nx;
    else if (room_tilemap[y + 1][x] == BGT_BLOCK) ++ny;
    else if (room_tilemap[y - 1][x] == BGT_BLOCK) --ny;
    if (horizontal ? distance(nx, sx) >= distance(x, sx)
                   : distance(ny, sy) >= distance(y, sy)) {
        sfx_play_tone_miss();
        clear_start(route[0], route[1]);
        for (i = 0; i < 4; ++i) {
            paint(nx + (i & 1), ny + (i >> 1), BGT_FLOOR, BGPAL_FLOOR);
            paint(route[2] + (i & 1), route[3] + (i >> 1), BGT_FLOOR3, BGPAL_CRYSTAL);
        }
        for (i = 0; i < 4; ++i)
            paint(route[0] + (i & 1), route[1] + (i >> 1), stone[i], BGPAL_WALL);
        nx = route[0];
        ny = route[1];
        route[4] = 0;
    } else {
        pitch = phrase[length - 4][route[4]++];
        if (nx == sx && ny == sy) {
            *bx = nx;
            *by = ny;
            sfx_play_rune_final(pitch);
            return 1;
        }
        sfx_play_rune(pitch);
    }
    *bx = nx;
    *by = ny;
    for (i = 0; i < 4; ++i) {
        x = sx + (i & 1);
        y = sy + (i >> 1);
        if (room_tilemap[y][x] == BGT_FLOOR)
            paint(x, y, BGT_FLOOR, BGPAL_DOOR);
    }
    return 0;
}

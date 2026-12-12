#pragma bank 5
// The Ember Crucible (#325): the one painter that turns puzzle state into
// tiles. The layout it reads is in crux_cells.c. See crux_room.h.

#include <gb/gb.h>

#include "core/types.h"
#include "game/crux_room.h"
#include "game/room.h"
#include "render/tiles.h"

#define WX(lx) ((u8)(CRUX_X0 + (lx)))
#define WY(ly) ((u8)(CRUX_Y0 + (ly)))


static void wset(u8 x, u8 y, u8 t) {
    if (y < ROOM_H) {
        if (x < ROOM_W) room_tilemap[y][x] = t;
        else room_world_extension[y][(u8)(x - ROOM_W)] = t;
    } else room_world_bottom[(u8)(y - ROOM_H)][x] = t;
}

static u8 want(char c) {
    switch (c) {
        case '.': return BGT_FLOOR;
        case 'X': return BGT_ARROW_TRAP;
        case 'a': return crux_phase ? BGT_FLOOR2 : BGT_PILLAR;
        case 'b': return crux_phase ? BGT_CRYSTAL : BGT_FLOOR2;
        case 'S': case 'R': return BGT_SWITCH;
        case 'T': return BGT_SWITCH_PRESSED;
        case 'P': return BGT_FLOOR3;
        case 'g': return (crux_gates & 1) ? BGT_DOOR_LOCKED : BGT_FLOOR;
        case 'v': return (crux_gates & 2) ? BGT_DOOR_LOCKED : BGT_FLOOR;
        case 'D': return (crux_key == 2) ? BGT_FLOOR : BGT_DOOR_LOCKED;
    }
    return BGT_WALL;
}

static u8 attr_of(u8 t) {
    if (t == BGT_CRYSTAL) return BGPAL_CRYSTAL;
    if (t == BGT_DOOR_LOCKED) return BGPAL_CRACK;
    if (t == BGT_SWITCH || t == BGT_SWITCH_PRESSED) return BGPAL_DOOR;
    if (t == BGT_WALL || t == BGT_PILLAR || t == BGT_ARROW_TRAP)
        return BGPAL_WALL;
    return BGPAL_FLOOR;
}

void crux_paint(u8 live) BANKED {
    u8 x, y, t, attr;
    for (y = 0; y < CRUX_H; ++y)
        for (x = 0; x < CRUX_W; ++x) {
            t = want(crux_cell(x, y));
            if (!live) { wset(WX(x), WY(y), t); continue; }
            if (room_tile_at_px((i16)(WX(x) << 3), (i16)(WY(y) << 3)) == t)
                continue;
            wset(WX(x), WY(y), t);
            attr = attr_of(t);
            wait_vbl_done();
            VBK_REG = 0;
            set_bkg_tiles(ROOM_BG_MAP_X(WX(x)), ROOM_BG_MAP_Y(WY(y)), 1, 1, &t);
            VBK_REG = 1;
            set_bkg_tiles(ROOM_BG_MAP_X(WX(x)), ROOM_BG_MAP_Y(WY(y)), 1, 1,
                &attr);
            VBK_REG = 0;
        }
}

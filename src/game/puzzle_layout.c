#pragma bank 41

#include <gb/gb.h>
#include "core/types.h"
#include "game/puzzle.h"
#include "game/puzzle_layout.h"
#include "game/room.h"
#include "render/tiles.h"

static const u8 row_x[4] = { 4, 8, 12, 16 };
static const u8 row_y[4] = { 7, 9, 7, 9 };

// The row is mirrored left-right and top-bottom by two seed bits, so its
// plates are not in the same four spots every run. The cross lanes are
// symmetric. Plates on row 7 get a floor apron on row 6, where the 12px
// feet box stands (#235). Row-9 plates stand on the road, but a body shoved
// onto one (a note crawler, by a Will pylon or a spawn repair) has its feet
// on rows 10-11, so those get the apron instead; crates are left whole.
void rune_row_place(u8 mix) BANKED {
    u8 i, j, n, r, t, x, y;
    u8 *p;
    for (i = 0; i < 4; ++i) {
        x = (mix & 0x40) ? (u8)(20 - row_x[i]) : row_x[i];
        y = (mix & 0x80) ? (u8)(16 - row_y[i]) : row_y[i];
        room_rune_x[i] = x;
        room_rune_y[i] = y;
        room_rune_pitch[i] = i;
        // Row 7: row 6, x-1..x+1. Row 9: rows 10-11, x-1..x+2.
        n = (y == 7) ? 3 : 8;
        r = (y == 7) ? 6 : 10;
        for (j = 0; j < n; ++j) {
            p = &room_tilemap[(u8)(r + (j >> 2))][(u8)(x - 1 + (j & 3))];
            t = *p;
            if (t < BGT_BLOCK || t > BGT_BLOCK_BR) *p = BGT_FLOOR;
        }
    }
}

static void seq_rect(u8 mir, u8 x0, u8 y0, u8 w, u8 h) {
    u8 x, y;
    if (mir & 1) x0 = (u8)(ROOM_W - x0 - w);
    if (mir & 2) y0 = (u8)(ROOM_H - y0 - h);
    for (y = y0; y < (u8)(y0 + h); ++y)
        for (x = x0; x < (u8)(x0 + w); ++x)
            room_tilemap[y][x] = BGT_FLOOR;
}

// Moved out of puzzle.c's bank 6, which has no room left (#1116); this
// file shares bank 41 with tide_room.c (bank 40 filled up on main).
void seq_court_place(u8 mir, u8 count, u8 *xs, u8 *ys) BANKED {
    u8 i;
    if (count == 3) {
        xs[0] = 5;  ys[0] = 8;
        xs[1] = 10; ys[1] = 5;
        xs[2] = 14; ys[2] = 10;
        // The phrase is mandatory progression, so its three visible aprons
        // must be one physical circuit even when the generated court beneath
        // them is a narrow horizontal or vertical lane.  A three-tile road
        // admits the champion's full 12px body without revealing the order.
        seq_rect(mir, 4, 7, 8, 3);
        seq_rect(mir, 9, 4, 3, 8);
        seq_rect(mir, 10, 9, 6, 3);
    } else {
        xs[0] = 3;  ys[0] = 4;
        xs[1] = 16; ys[1] = 4;
        xs[2] = 4;  ys[2] = 12;
        xs[3] = 15; ys[3] = 12;
        xs[4] = 10; ys[4] = 8;
        // Four/five-note Waystones span the whole compact court. Connect the
        // upper and lower rune roads through the center pivot before laying
        // the switches; merely clearing five isolated 3x3 aprons can leave a
        // lower note marooned behind otherwise valid procedural cover.
        seq_rect(mir, 2, 3, 16, 3);
        seq_rect(mir, 3, 11, 14, 3);
        seq_rect(mir, 9, 3, 3, 11);
    }
    for (i = 0; i < count; ++i) {
        if (mir & 1) xs[i] = (u8)(ROOM_W - 1 - xs[i]);
        if (mir & 2) ys[i] = (u8)(ROOM_H - 1 - ys[i]);
    }
}

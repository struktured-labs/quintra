#pragma bank 40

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

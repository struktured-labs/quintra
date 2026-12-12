#pragma bank 23
// The Ember Crucible (#325): the authored layout. See crux_room.h.

#include <gb/gb.h>

#include "core/types.h"
#include "game/crux_room.h"

// CRUX-LAYOUT-BEGIN (mirrored by scripts/test_crux_room.py)
// '#' wall  '.' floor  'X' trap-slit wall  'a' cairn (up in phase 0)
// 'b' crystal (up in phase 1)  'S' phase switch  'T' teleport pad
// 'P' pack plate  'g' hall gate  'v' vault gate  'D' key door
// 'R' entrance reset plate (a BG switch, #1003)
static const char crux_layout[CRUX_H][CRUX_W + 1] = {
    "##################",
    "#....#......#....#",   // vault | arena | pad nook
    "#....#......#....#",
    "#....v......#.TT.#",
    "#....v......#....#",
    "#....#......#....#",
    "#.TT.#XXPPXX#....#",
    "#....#XX..XX#....#",
    "########gg####bb##",
    "#................#",   // hall
    "#...............S#",
    "###aa#############",
    "#.....bb.........#",   // Jagger lane
    "#.....bb.........#",
    "###..#############",
    "#RR...........#..#",   // foyer | reward nook
    "#RR....S......#..#",
    "..............D..#",   // entrance (west wall, rows 17..18)
    "..............D..#",
    "##################",
};
// CRUX-LAYOUT-END

// The layout cell under a local tile; '#' outside the chamber.
char crux_cell(u8 lx, u8 ly) BANKED {
    return (lx < CRUX_W && ly < CRUX_H) ? crux_layout[ly][lx] : '#';
}

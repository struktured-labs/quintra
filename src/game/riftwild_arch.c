#pragma bank 38
// #900: a woken arch, vault or stair portal (10,8) stands in a clearing.
// Riftwild terrain that reached its 3x3 ring read as the arch sitting on a
// riverbank, and the aligned cell beside it was not standable (gate 21's
// Riverplain stream). Pinned to bank 38: the terrain painter's bank 11 has
// no headroom left (check_rom_layout.py's 256-byte floor).
//
// RNG-free and run after every other terrain pass, so the field's
// geography and procgen parity are unchanged outside the ring.

#include <gb/gb.h>

#include "core/types.h"
#include "game/riftwild_setpiece.h"
#include "game/room.h"
#include "render/tiles.h"

void riftwild_arch_ring(u8 base) BANKED {
    u8 x, y;
    for (y = RIFTWILD_ARCH_Y - 1; y <= RIFTWILD_ARCH_Y + 1; ++y)
        for (x = RIFTWILD_ARCH_X - 1; x <= RIFTWILD_ARCH_X + 1; ++x)
            if ((x != RIFTWILD_ARCH_X || y != RIFTWILD_ARCH_Y)
                && room_tilemap[y][x] != BGT_PATH)
                room_tilemap[y][x] = base;
    room_tilemap[RIFTWILD_ARCH_Y][RIFTWILD_ARCH_X] = BGT_PORTAL;
}

// Moved from riftwild_terrain.c (bank 11 headroom, #900). Every cell it
// writes lies in the compact 20x17 plane (x <= 12, y <= 10).
void riftwild_return_landing(u8 base) BANKED {
    u8 x, y;
    // Boss exits enter fields 0, 8, and 21 from a non-graph threshold. Give
    // that centered arrival a body-safe outdoor apron before reachability
    // marks encounters; otherwise a climate ridge can suppress the complete
    // field roster or make the hero's first step an apparent soft lock.
    for (y = 1; y <= 5; ++y)
        for (x = 7; x <= 12; ++x)
            room_tilemap[y][x] = ((x == 9 || x == 10) ? BGT_PATH : base);
    // Join the apron to the permanent field crossing through any ridge/lake
    // feature, so encounter placement and the player share the full region.
    for (y = 5; y <= 10; ++y)
        room_tilemap[y][9] = BGT_PATH, room_tilemap[y][10] = BGT_PATH;
}

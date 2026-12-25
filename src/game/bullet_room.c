#pragma bank 9   /* pinned: see bullet_kit.h for the kit's banks */
// What the bullet kit (#1766) asks of the room and the hero.
#include <gb/gb.h>

#include "game/bullet_kit.h"
#include "game/magic.h"
#include "game/player.h"
#include "game/procgen.h"
#include "game/room.h"
#include "game/run_state.h"
#include "render/caster_fx_art.h"   // bas_art_have

static u8 kit_art_room;          // magic_room_serial the tiles were loaded in

u8 kit_ready(void) BANKED {
    if (bas_art_have || room_world_width > 248 || room_world_height > 248) return 0;
    if (kit_art_room != magic_room_serial) {
        kit_art_room = magic_room_serial;
        kit_load_art();
        if (procgen_current_room_is_boss) kit_pearl_art();
    }
    return 1;
}

u8 kit_aim(u8 x, u8 y) BANKED {
    u8 hx = (u8)(player.x + 8), hy = (u8)(player.y + 12);
    u8 lo = hx > x ? (u8)(hx - x) : (u8)(x - hx);
    u8 hi = hy > y ? (u8)(hy - y) : (u8)(y - hy);
    u8 wide = lo > hi, a = 4;
    if (wide) { a = lo; lo = hi; hi = a; a = 4; }
    if (lo < (u8)(hi >> 2)) a = 0;
    else if (lo < (u8)(hi - (hi >> 2))) a = 2;
    if (wide) a = (u8)(8u - a);
    if (hy > y) a = (u8)(16u - a);
    if (hx < x) a = (u8)(32u - a);
    return a;                    // kit_shot takes any angle mod 32
}

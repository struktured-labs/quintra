#pragma bank 61
// Hero Clones (#1743): calling them up (see hero_clones.h).
#include <gb/gb.h>
#include "core/rng.h"
#include "core/types.h"
#include "game/entity.h"
#include "game/hero_clones.h"
#include "game/magic.h"
#include "game/player.h"
#include "game/room.h"

void hero_clones_begin(void) BANKED {
    static const i8 ox[HERO_CLONES_MAX] = { -16, 16,   0,  0, -16 };
    static const i8 oy[HERO_CLONES_MAX] = {   0,  0, -16, 16, -16 };
    u8 i, k, n = (u8)(HERO_CLONES_MIN
        + rng_range(HERO_CLONES_MAX - HERO_CLONES_MIN + 1));
    // A busy screen gets the fewest: five beside eight monsters cost 3-7% of
    // the frames, three 1-2%.
    for (i = 0, k = 0; (i = entity_next_of_type_far(i, ENT_ENEMY)) != 0xFF; ++i)
        if (entities[i].flags & EF_ON_SCREEN) ++k;
    if (k >= 8) n = HERO_CLONES_MIN;
    if (hero_clones_room != magic_room_serial) hero_clones_n = 0;
    hero_clones_art = 0;
    hero_clones_room = magic_room_serial;
    // Taken again: the ones still out stay where they are.
    for (i = hero_clones_n; i < n; ++i) {
        i16 x = (i16)player.x + ox[i];
        i16 y = (i16)player.y + oy[i];
        if (!room_player_position_clear(x, y)) {
            x = (i16)player.x;
            y = (i16)player.y;
        } else if (room_player_position_clear((i16)(x + ox[i]), (i16)(y + oy[i]))) {
            x += ox[i];                 // room for two bodies' width (#1826)
            y += oy[i];
        }
        hero_clones_x[i] = (u8)x;
        hero_clones_y[i] = (u8)y;
        hero_clones_dir[i] = (u8)(rng_next_u8() & 7);
        hero_clones_cool[i] = (u8)(6 + (i << 2));
    }
    if (n > hero_clones_n) hero_clones_n = n;
}

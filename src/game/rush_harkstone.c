#pragma bank 54

#include "core/rng.h"
#include "game/boss_projectile.h"
#include "game/player.h"

// Bearings in 32nds of a turn clockwise from north. Quantize the slope
// in one octant, then mirror it. No division in the volley path.
static u8 bearing(i16 dx, i16 dy) {
    u16 x = dx < 0 ? -dx : dx, y = dy < 0 ? -dy : dy;
    u16 small = x < y ? x : y, large = x < y ? y : x;
    u8 d = small * 10 < large ? 0 : small * 10 < large * 3 ? 1 :
           small * 2 < large ? 2 : small * 5 < large * 4 ? 3 : 4;
    if (x > y) d = 8 - d;
    if (dy > 0) d = 16 - d;
    return dx < 0 ? (32 - d) & 31 : d;
}

// Caller owns the projectile batch. Aim once on release so a sidestep
// still works. Leave a wider lane on one side of the asymmetric fan.
void rush_stone_fan(i16 cx, i16 cy, u8 damage) BANKED {
    static const i8 fans[3][5] = {
        {0, -4, 4, -8, 8}, {0, -3, 5, -6, 10}, {0, 3, -5, 6, -10}
    };
    i16 dx = player.x + 8 - cx, dy = player.y + 12 - cy;
    u8 aim = bearing(dx, dy), fan = rng_range(3), k, slot;
    u8 close = dx > -36 && dx < 36 && dy > -36 && dy < 36;
    for (k = 0; k < (close ? 3 : 5); ++k) {
        slot = boss_projectile_spawn(cx, cy, (aim + fans[fan][k]) & 31,
                                     BOSS_SHOT_LANE, 0, damage);
        if (slot != 0xFF) entities[slot].state = !close && k < 3 ? 3 : 2;
    }
}

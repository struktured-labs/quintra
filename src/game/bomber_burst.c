#pragma bank 44
// Bomber death burst. Lives outside bank 3 so combat.c only pays for a call.

#include <gb/gb.h>

#include "core/types.h"
#include "game/entity.h"
#include "game/projectile.h"
#include "game/run_state.h"
#include "game/bomber_burst.h"

// Before this change every spark carried the Bomber's contact damage (2, or 3
// for an elite), and starting DEF 1-2 soaked it to a single half-heart. Each
// spark now adds 1 plus one more per two stages cleared: 3 in Crystal up to
// 7 in Void (base 2). DEF still soaks it as usual, and Easy still takes one
// half-heart from any hit (combat.c).
u8 bomber_burst_damage(u8 base) BANKED {
    u8 stage = run_state.bosses_beaten;
    if (stage > 8) stage = 8;
    return (u8)(base + 1 + (stage >> 1));
}

void bomber_burst(u8 j) BANKED {
    i16 x = FIX8_TO_INT(entities[j].x);
    i16 y = FIX8_TO_INT(entities[j].y);
    u8 d = bomber_burst_damage(entities[j].damage);
    projectile_spawn_enemy(x, y, 0, -2, d);
    projectile_spawn_enemy(x, y, 0,  2, d);
    projectile_spawn_enemy(x, y, -2, 0, d);
    projectile_spawn_enemy(x, y,  2, 0, d);
}

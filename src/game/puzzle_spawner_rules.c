#pragma bank 50   // pinned: banks 1-31 are full
// What a puzzle room's spawn sources may do (#1280, #1771): when the room is
// full, and what a spawned body drops. The sources are in puzzle_spawner.c,
// the numbers in stat_curve.h.

#include <gb/gb.h>

#include "core/rng.h"
#include "core/types.h"
#include "game/antidote.h"
#include "game/entity.h"
#include "game/pickup.h"
#include "game/player.h"
#include "game/puzzle_spawner.h"
#include "game/run_state.h"
#include "game/stat_curve.h"
#include "generated/enemies.h"

static u8 stage_i(void) {
    return (run_state.bosses_beaten > 8) ? 8 : run_state.bosses_beaten;
}

// The room is full, or the stage's cap of bodies (Easy: one fewer) is close
// enough to bother the hero already.
u8 puzzle_spawner_full(void) BANKED {
    static const u8 caps[9] = SPAWNER_CAP;
    u8 i, cap = caps[stage_i()];
    if (puzzle_spawner_live_full()) return 1;
    if (RUN_IS_EASY() && cap > 1) cap--;
    if (entity_enemy_count >= (u8)(cap + SPAWNER_FAR)) return 1;
    for (i = 0; i < MAX_ENTITIES; ++i) {
        entity_t *e = &entities[i];
        i16 d;
        if (!(e->flags & EF_ACTIVE) || e->type != ENT_ENEMY
            || ENEMY_IS_CLEAR_HAZARD(e)) continue;
        d = FIX8_TO_INT(e->x) - (i16)player.x;
        if (d <= -SPAWNER_NEAR || d >= SPAWNER_NEAR) continue;
        d = FIX8_TO_INT(e->y) - (i16)player.y;
        if (d > -SPAWNER_NEAR && d < SPAWNER_NEAR && !--cap) return 1;
    }
    return 0;
}

void puzzle_spawner_kill_drop(u8 j, u8 eid) BANKED {
    fix8_t x = entities[j].x, y = entities[j].y;
    if (entities[j].x_frac == PUZZLE_SPAWN_TAG
        || entities[j].x_frac == SUMMON_COIN_TAG) {
        // Its source rests a while after the kill (#2102).
        if (entities[j].x_frac == PUZZLE_SPAWN_TAG)
            puzzle_spawner_hold(SPAWN_KILL_FRAMES >> 2);
        // At most a single coin; never a heart, item or tool.
        if ((rng_next_u8() & (SPAWNER_COIN_IN - 1)) == 0) pickup_spawn(PICKUP_COIN_1, x, y);
        return;
    }
    if (!antidote_try_drop(eid, x, y)) pickup_roll_drop(x, y);
}

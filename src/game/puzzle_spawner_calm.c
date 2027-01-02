#pragma bank 18   // free for any lane (bank map, Dec 25); bank 50 is full
// #2102: calmer puzzle spawners. Both kinds of source (puzzle_spawner.c and a
// Prism chamber's burrows, prism_spawner.c) ask here how many of their bodies
// may live, when their clock rests (switch work, a kill, or the part of a
// long period their clock byte cannot hold) and how long a period is. The
// numbers are in stat_curve.h.

#include <gb/gb.h>

#include "core/types.h"
#include "game/entity.h"
#include "game/player.h"
#include "game/puzzle.h"
#include "game/puzzle_spawner.h"
#include "game/run_state.h"
#include "game/stat_curve.h"

extern u8 prism_seconds;   // prism_toggle.c: the running strike clock

// 4-frame steps the sources' clock waits before it counts again (#2102).
u8 puzzle_spawner_rest;

static u8 stage_i(void) {
    return (run_state.bosses_beaten > 8) ? 8 : run_state.bosses_beaten;
}

u8 puzzle_spawner_live_full(void) BANKED {
    static const u8 caps[9] = SPAWN_LIVE_CAP;
    u8 i, n = 0;
    for (i = 0; i < MAX_ENTITIES; ++i) {
        entity_t *e = &entities[i];
        if ((e->flags & EF_ACTIVE) && e->type == ENT_ENEMY && PUZZLE_SPAWNED(e)) n++;
    }
    return (u8)(n >= caps[stage_i()]);
}

void puzzle_spawner_hold(u8 steps) BANKED {
    if (puzzle_spawner_rest < steps) puzzle_spawner_rest = steps;
}

u8 puzzle_spawner_resting(void) BANKED {
    if (room_puzzle_kind == PUZZLE_PRISM_TOGGLE && prism_seconds) return 1;
    if (room_puzzle_kind == PUZZLE_RUNE_SEQUENCE
        || room_puzzle_kind == PUZZLE_PHASE_SWITCH) {
        // Feet as the plates read them (rune_row.c, puzzle.c).
        i16 fx = (i16)(player.x + 8), fy = (i16)(player.y + 12);
        u8 i;
        for (i = 0; i < room_rune_count; ++i) {
            i16 dx = (i16)((i16)room_rune_x[i] * 8 + 4) - fx;
            i16 dy = (i16)((i16)room_rune_y[i] * 8 + 4) - fy;
            if (dx > -SPAWN_WORK_NEAR && dx < SPAWN_WORK_NEAR
                && dy > -SPAWN_WORK_NEAR && dy < SPAWN_WORK_NEAR) {
                puzzle_spawner_hold(SPAWN_WORK_FRAMES >> 2);
                break;
            }
        }
    }
    if (!puzzle_spawner_rest) return 0;
    puzzle_spawner_rest--;
    return 1;
}

u8 puzzle_spawner_period(u8 prism, u8 first) BANKED {
    static const u16 room[9] = SPAWNER_PERIOD;
    static const u16 chamber[9] = PRISM_SPAWN_PERIOD;
    u16 f = prism ? chamber[stage_i()] : room[stage_i()];
    // A room source's clock keeps bit 7 for the source that sends.
    u8 most = prism ? 255 : 127;
    if (first) puzzle_spawner_rest = 0;
    if (RUN_IS_EASY()) f = (u16)(f + (f >> 1));
    f >>= 2;
    if (f > most) {
        puzzle_spawner_hold((u8)(f - most));
        f = most;
    }
    return (u8)f;
}

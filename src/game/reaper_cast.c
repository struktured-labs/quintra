#pragma bank 32
// Reaper mortal-cast release (#315). The scythe aims at the hero when it
// leaves the blade, on a sixteen-way grid (two pixels a frame on the major
// axis), so an off-axis stand-off spot is no longer outside every lane. The
// two side wings keep their old spread: 45 degrees either side of the cut.

#include <gb/gb.h>

#include "core/types.h"
#include "game/boss_projectile.h"
#include "game/enemy_ai.h"
#include "game/entity.h"
#include "game/player.h"
#include "game/projectile.h"
#include "game/reaper_cast.h"
#include "game/run_state.h"
#include "render/tiles.h"
#include "content.h"
#include "game/enemy_def.h"

// Sixteen-way unit steps, clockwise from north (boss angle32 = a16 * 2).
static const i8 v16x[16] = { 0, 1, 2, 2, 2, 2, 2, 1, 0, -1, -2, -2, -2, -2, -2, -1 };
static const i8 v16y[16] = { -2, -2, -2, -1, 0, 1, 2, 2, 2, 2, 2, 1, 0, -1, -2, -2 };

// Steps from the major axis toward the diagonal: 0, 1 (about 26 deg), 2.
static u8 lean(i16 minor, i16 major) {
    if ((minor << 2) < major) return 0;
    if ((minor << 2) < major * 3) return 1;
    return 2;
}

static u8 aim16(const entity_t *e) {
    i16 dx = (i16)player.x + 8 - (FIX8_TO_INT(e->x) + 5);
    i16 dy = (i16)player.y + 8 - (FIX8_TO_INT(e->y) + 6);
    i16 ax = dx < 0 ? -dx : dx, ay = dy < 0 ? -dy : dy;
    u8 f;
    if (ax >= ay) {
        f = lean(ay, ax);
        if (dy < 0) f = (u8)-f;
        return (u8)((dx >= 0 ? 4 + f : 12 - f) & 15);
    }
    f = lean(ax, ay);
    if (dx < 0) f = (u8)-f;
    return (u8)((dy >= 0 ? 8 - f : f) & 15);
}

// 0 for stages 1-3, 1 for stages 4-6, 2 for stages 7-9 and the descent.
u8 reaper_stage_tier(void) BANKED {
    u8 s = run_state.bosses_beaten;
    return s >= 6 ? 2 : s >= 3 ? 1 : 0;
}

void stage_reaper_release(entity_t *e) BANKED {
    u8 a = aim16(e);
    u8 side;
    u8 shot = projectile_spawn_enemy_v(
        FIX8_TO_INT(e->x) + 4, FIX8_TO_INT(e->y) + 5, v16x[a], v16y[a], 1);
    e->ai_data[4] = (u8)(((a + 1) >> 1) & 7);
    if (shot != 0xFF) {
        entities[shot].sprite_tile = SPR_FX_MORTAL_SCYTHE;
        entities[shot].palette = 4;
        entities[shot].hitbox = (u8)0xAA;
        entities[shot].state_timer = 100;
        entities[shot].ai_data[6] = PROJ_AUX_MORTAL_SCYTHE;
    }
    // Two slower side lanes make the mortal cast a room event rather than
    // one tiny projectile that can pass unnoticed. They deal ordinary
    // damage; only the clearly distinct central scythe owns the
    // cut-to-one-heart rule.
    // #284: later stages ramp the cast through bullets, not raw numbers.
    // Normal adds a +-90 degree flank pair from stage 4 and a +-135 degree
    // rear pair from stage 7; every lane stays 45 degrees from its
    // neighbour, so the fan is denser but its gaps remain readable. Pairs
    // spawn inner first: when the room's projectile budget is pinched, the
    // rear lanes are the ones that drop, and always both together.
    if (!RUN_IS_EASY()) {
        u8 spread, last = (u8)(4 + (reaper_stage_tier() << 2));
        for (spread = 4; spread <= last; spread += 4) {
            // The original +-45 degree wings keep their splitting wave; the
            // added flank and rear lanes fly straight and never split, so
            // they widen the cast without multiplying the shot count.
            u8 pattern = spread == 4 ? BOSS_SHOT_WAVE : BOSS_SHOT_LANE;
            u8 gen = spread == 4 ? 1 : 0;
            u8 cw = boss_projectile_spawn(e->x + 4, e->y + 5,
                (u8)(((a << 1) + spread) & 31), pattern, gen, 2);
            if (cw == 0xFF) break;
            if (boss_projectile_spawn(e->x + 4, e->y + 5,
                    (u8)(((a << 1) - spread) & 31), pattern, gen, 2)
                    == 0xFF) {
                entity_kill(cw);   // never a lopsided fan
                break;
            }
        }
    } else for (side = 0; side < 2; ++side) {
        u8 wing = (u8)((e->ai_data[4] + (side ? 7 : 1)) & 7);
        // Easy keeps its original two slower side lanes.
        wing = projectile_spawn_enemy_v(
            FIX8_TO_INT(e->x) + 4, FIX8_TO_INT(e->y) + 5,
            dir8_dx[wing], dir8_dy[wing], 2);
        if (wing != 0xFF) {
            entities[wing].palette = 4;
            entities[wing].state_timer = 110;
        }
    }
    {
        enemy_def_t edef;
        enemy_load_def(ENEMY_STAGE_REAPER, &edef);
        e->palette = (e->flags & EF_ELITE) ? 6 : edef.palette;
    }
}

#pragma bank 6
#include <gb/gb.h>

#include "audio/sfx.h"
#include "core/types.h"
#include "game/enemy_ai.h"
#include "game/entity.h"
#include "game/player.h"
#include "render/tiles.h"
#include "content.h"
#include "game/enemy_def.h"
#include "game/loop.h"

// A Rift Ooze's two crawler fragments are real enemies: kill either before
// their scatter clock ends, or they reverse course and reform a weakened ooze.
// The merge reuses one fragment slot, so it remains safe at the 32-entity cap.
void ooze_fragment_update(entity_t *e, u8 idx) BANKED {
    u8 i;
    // #1059 backstop: a fragment that ends up inside a solid tile (a raised
    // cairn, a regrown crystal, any placement the split missed) can neither
    // move nor be shot. Dissolve it rather than let it hold the room's seal.
    if ((((u8)loop_frame_counter ^ idx) & 15) == 0 && !ooze_fragment_pose_ok(idx)) {
        fx_spawn(SPR_FX_IMPACT, 0x05, FIX8_TO_INT(e->x), FIX8_TO_INT(e->y), 14);
        entity_kill(idx);
        return;
    }
    if (e->ai_data[1] != 0) {
        e->ai_data[1]--;
        // Scatter in the ordinary crawler cadence before the magnetic return.
        if ((e->ai_data[1] & 3) == 0) {
            i8 dx = dir8_dx[e->state & 7], dy = dir8_dy[e->state & 7];
            if (!enemy_try_step(e, dx, dy)) e->state = (u8)((e->state + 3) & 7);
        }
        return;
    }

    for (i = 0; i < MAX_ENTITIES; ++i) {
        entity_t *other = &entities[i];
        i16 ex, ey, ox, oy;
        i16 dx, dy;
        if (i == idx || !(other->flags & EF_ACTIVE) || other->type != ENT_ENEMY
            || other->ai_data[0] != ENEMY_BLUE_CRAWLER
            || other->ai_data[2] != ENEMY_AUX_OOZE_FRAGMENT) continue;
        ex = FIX8_TO_INT(e->x); ey = FIX8_TO_INT(e->y);
        ox = FIX8_TO_INT(other->x); oy = FIX8_TO_INT(other->y);
        dx = ox - ex; dy = oy - ey;
        if (dx < 0) dx = -dx;
        if (dy < 0) dy = -dy;
        // Only the higher-index fragment resolves the merge. This prevents
        // both updates from consuming each other in the same frame.
        if (dx <= 12 && dy <= 12 && idx > i) {
            e->x = FIX8((ex + ox) >> 1);
            e->y = FIX8((ey + oy) >> 1);
            e->ai_data[0] = ENEMY_RIFT_OOZE;
            // #1262: the midpoint of two legal crawler poses can be a wall
            // for the Ooze (crawlers walk by the feet rule; the Ooze's box
            // must be clear), and an Ooze reformed there never moves and
            // cannot be shot. Settle it as the split does (#1059); with no
            // legal pose near, the pair stays apart this frame.
            if (!ooze_fragment_settle(idx)) {
                e->x = FIX8(ex);
                e->y = FIX8(ey);
                e->ai_data[0] = ENEMY_BLUE_CRAWLER;
                return;
            }
            e->ai_data[1] = e->ai_data[2] = 0;
            e->state = 0;
            e->state_timer = 30;
            {
                enemy_def_t edef;
                enemy_load_def(ENEMY_RIFT_OOZE, &edef);
                e->sprite_tile = edef.sprite_set;
                e->palette = edef.palette;
                e->damage = edef.stats.damage;
            }
            // A reformed ooze is a pressure reset, not a full second boss.
            e->hp = 8;
            e->ai_data[7] = 10;
            entity_kill(i);
            fx_spawn(SPR_FX_IMPACT, 0x05, ex, ey, 14);
            sfx_play(SFX_ROAR);
            return;
        }
        // The pair has found one another. Pull along one axis at a time so
        // their 8px bodies still honor every pillar and corridor.
        if ((e->state_timer++ & 1) == 0) {
            if (dx >= dy) enemy_try_step(e, ox > ex ? 1 : -1, 0);
            else enemy_try_step(e, 0, oy > ey ? 1 : -1);
        }
        return;
    }

    // Once its twin dies, the last fragile shard becomes a tiny hunter. A
    // direction-only wanderer could circle behind generated cover forever and
    // own the last seal despite having just two HP. Pursuing the player's live
    // row/column keeps the split threatening and guarantees it eventually
    // presents an honest firing lane instead of silently soft-locking a court.
    if ((e->state_timer++ & 1) == 0) {
        i16 ex = FIX8_TO_INT(e->x), ey = FIX8_TO_INT(e->y);
        i16 dx = (i16)player.x - ex, dy = (i16)player.y - ey;
        i16 ax = dx < 0 ? -dx : dx, ay = dy < 0 ? -dy : dy;
        i8 sx = dx > 0 ? 1 : dx < 0 ? -1 : 0;
        i8 sy = dy > 0 ? 1 : dy < 0 ? -1 : 0;
        if (ax >= ay) {
            if ((!sx || !enemy_try_step(e, sx, 0)) && sy)
                enemy_try_step(e, 0, sy);
        } else if ((!sy || !enemy_try_step(e, 0, sy)) && sx) {
            enemy_try_step(e, sx, 0);
        }
    }
}

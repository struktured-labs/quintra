#pragma bank 13

#include "audio/sfx.h"
#include "game/dungeon_director.h"
#include "game/enemy_ai.h"
#include "game/entity.h"
#include "game/hunt_threat.h"
#include "game/player.h"
#include "game/projectile.h"
#include "game/boss_projectile.h"
#include "game/boss_unstick.h"
#include "game/procgen.h"
#include "game/run_state.h"

void enemy_pattern_emit(entity_t *e, u8 direction, u8 palette) BANKED {
    u8 i, hostile = 0, free = 0;
    if (!RUN_IS_EASY() && !procgen_current_room_is_boss) {
        i=boss_projectile_spawn(e->x+6,e->y+6,(direction&7)<<2,BOSS_SHOT_WAVE,0,e->damage);
        if (i!=0xFF) entities[i].palette=palette;
        return;
    }
    for (i = 0; i < MAX_ENTITIES; ++i) {
        if (!(entities[i].flags & EF_ACTIVE)) free++;
        else if (entities[i].type == ENT_PROJECTILE
            && !(entities[i].flags & EF_PLAYER_PROJ)) hostile++;
    }
    if (hostile >= 12 || free <= 4) return;
    i = projectile_spawn_enemy_v(e->x + 6, e->y + 6,
        dir8_dx[direction & 7], dir8_dy[direction & 7], e->damage);
    if (i != 0xFF) {
        entities[i].state_timer = 110;
        entities[i].palette = palette;
    }
}

u8 enemy_return_variant(entity_t *e) BANKED {
    u8 variant = run_state.bosses_beaten % 3;
    i8 dx = player.x > e->x ? 1 : -1;
    i8 dy = player.y > e->y ? 1 : -1;
    if (!variant || room_return_echo_kind < 4) return 0;
    // #2096: a body pinned in its stalk blinks out (boss_unstick.c).
    boss_unstick_tick(e);
    if (e->ai_data[3]) e->ai_data[3]--;
    if (e->ai_data[2] == 0) {
        // #2096: variant 1 circles the hero, but only once it is within
        // 56 px; farther off it closes in first. Variant 2 stalks on both
        // axes. Both slide along a wall in the way (boss_close_in); the
        // old strafe-only and x-only steps let a hedge stop them for good.
        // A step every other tick, not every fourth: with the tell, the
        // volley and the rest standing still, the old pace covered about
        // 24 px a 256-tick cycle, and the stage-2 eye "barely moved".
        if ((++e->ai_data[1] & 1) == 0) {
            if (variant == 1) {
                if (!boss_close_in(e, 56) && !enemy_try_step(e, dy, -dx))
                    enemy_try_step(e, -dy, dx);
            } else boss_close_in(e, 0);
        }
        if (!e->ai_data[3]) {
            e->ai_data[4] = (player.x - e->x > 0) ? 2 : 6;
            if ((player.y - e->y > 32) || (e->y - player.y > 32))
                e->ai_data[4] = player.y > e->y ? 4 : 0;
            if (variant == 2) e->ai_data[4] = hunt_dash_aim(e);   // #2070
            e->ai_data[2] = 1;
            // The mortal dash tells as long as the Reaper's scythe (#2070).
            e->ai_data[3] = variant == 2 ? 42 : 32;
            e->ai_data[7] = 16;
            sfx_play(SFX_TICK);
        }
    } else if (e->ai_data[2] == 1) {
        if (variant == 2) hunt_dash_tell(e);
        if (!e->ai_data[3]) {
            e->ai_data[2] = 2;
            e->ai_data[3] = variant == 1 ? 64 : 24;
            sfx_play(SFX_ROAR);
        }
    } else if (e->ai_data[2] == 2) {
        if (variant == 1) {
            if (!(e->ai_data[3] & 7)) {
                if (RUN_IS_EASY()) enemy_pattern_emit(e, (u8)(e->ai_data[4]++), 6);
                else boss_projectile_spawn(e->x+6,e->y+6,
                    (e->ai_data[4]++ << 2)&31,BOSS_SHOT_WAVE,
                    e->ai_data[3]==56 ? 2 : 0,e->damage);
            }
        } else {
            u8 d = e->ai_data[4];
            enemy_try_step(e, dir8_dx[d], dir8_dy[d]);
            enemy_try_step(e, dir8_dx[d], dir8_dy[d]);
            hunt_dash_strike(e);                 // #2070: the dash is mortal
            if (!(e->ai_data[3] & 7)) {
                if (RUN_IS_EASY()) {
                    enemy_pattern_emit(e, (u8)(d + 2), 4);
                    enemy_pattern_emit(e, (u8)(d + 6), 4);
                } else {
                    boss_projectile_spawn(e->x+6,e->y+6,((d+2)<<2)&31,BOSS_SHOT_ARC,1,e->damage);
                    boss_projectile_spawn(e->x+6,e->y+6,((d+6)<<2)&31,BOSS_SHOT_ARC,1,e->damage);
                }
            }
        }
        if (!e->ai_data[3]) { e->ai_data[2] = 3; e->ai_data[3] = 64; }
    } else {
        // The rest: the first half still (the hero's opening), then it
        // starts to move again (#2096).
        if (e->ai_data[3] < 32 && !(e->ai_data[3] & 3))
            boss_close_in(e, variant == 1 ? 56 : 0);
        if (!e->ai_data[3]) {
            e->ai_data[2] = 0;
            e->ai_data[3] = 96;
        }
    }
    return 1;
}

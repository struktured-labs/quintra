#pragma bank 32
#include "game/bullet_kit.h"
#include "game/boss_phase.h"
#include "game/boss_projectile.h"
#include "game/player.h"
#include "game/run_state.h"
#include "audio/sfx.h"
#include "render/hud.h"
#include "game/fight_relief.h"
#include "game/boss_rush.h"
#include "content.h"

// Reaper Soul Link collisions, split from boss_phase.c to keep bank 15
// above its emergency floor (#318).
static void hurt(u8 damage) {
    if (player.iframes || player.shield_timer) return;
    if (RUN_IS_EASY()) damage = 1;
    player.hp = player.hp > damage ? player.hp - damage : 0;
    player.iframes = 45;
    hud_redraw_hp();
    sfx_play(SFX_HURT);
}

u8 boss_link_reflect(entity_t *boss, entity_t *shot, u8 damage) BANKED {
    if (!boss_link_active || boss->ai_data[0] != ENEMY_STONE_SENTINEL
        || !(boss->ai_data[3]&1) || boss->ai_data[2]!=5
        || shot->ai_data[6]==KIT_BATTED      // a batted pearl passes the link
        || (shot->ai_data[4]&PROJ_PRELINK)) return 0;
    damage = damage>2 ? 2 : damage;
    // #1545: in the post-win descent the reflect is a Colossus hit like the
    // rest and takes the descent hit share (fight_colossus_soak). The share
    // made the Reaper's fight last minutes, and an uncut reflect over them
    // won 1 and 0 of 10 at average and bot tier. A reflect cut to 0 still
    // spends the shot but grants no i-frames. Campaign reflects are as they were.
    if (run_state.bosses_beaten >= BOSSES_TO_WIN && !rush_active) {
        damage = fight_colossus_soak(damage);
        if (!damage) {
            fight_block_sfx();   // #1645: heard as a block
            return 1;
        }
    }
    hurt(damage);
    return 1;
}

void boss_link_share(u8 source, u8 damage) BANKED {
    u8 i;
    if (!boss_link_active) return;
    if (!(entities[source].flags&EF_BOSS_PROJECTILE)
        && !(entities[source].type==ENT_ENEMY && entities[source].ai_data[0]==ENEMY_STONE_SENTINEL)) return;
    for (i=0;i<MAX_ENTITIES;++i)
        if (entities[i].type==ENT_ENEMY && entities[i].ai_data[0]==ENEMY_STONE_SENTINEL
            && (entities[i].ai_data[3]&1) && entities[i].ai_data[2]==5) {
            if (entities[i].hp > damage) entities[i].hp -= damage;
            else {
                entities[i].hp = 0;
                boss_link_pending = i + 1;
                boss_link_active = 0;
            }
            entities[i].ai_data[7]=8;
            return;
        }
}

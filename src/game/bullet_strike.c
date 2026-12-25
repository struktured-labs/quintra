#pragma bank 39   /* pinned: see bullet_kit.h for the kit's banks */
// What a bat does to the pearl (#1766, bullet_bat.c).
#include <gb/gb.h>

#include "audio/sfx.h"
#include "game/bullet_kit.h"
#include "game/combat.h"
#include "render/tiles.h"

// Send pearl i back.
void kit_bat(u8 i) BANKED {
    entity_t *e = entities;
    u8 k, to = 0;
    // Its mark: the Colossus, else the last enemy up. (large_boss_index is not
    // set for a boss drawn from sprites.)
    for (k = 0; k < MAX_ENTITIES; ++k, ++e)
        if (e->type == ENT_ENEMY) {
            to = k;
            if (e->ai_data[3] & 1u) break;
        }
    e = &entities[i];
    e->ai_data[0] = to;
    e->flags |= EF_PLAYER_PROJ;
    e->ai_data[6] = KIT_BATTED;
    e->vx = e->vy = 0;           // bullet_return.c flies it
    e->ai_data[3] = 0;           // no PROJ_FLAG
    e->ai_data[1] = 3;           // a skipped boss spiral still; no weakness counts
    e->damage = KIT_BAT_DAMAGE;
    e->state_timer = 90;
    e->palette = 0x0D;           // gold: it is the hero's now
    kit_pearls = 8;
    fx_spawn(SPR_FX_IMPACT, 5, (i16)e->x + 4, (i16)e->y + 4, 8);
    if (g_hitstop < 3) g_hitstop = 3;
    sfx_play(SFX_WEAK);
}

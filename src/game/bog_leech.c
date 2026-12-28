#pragma bank 70   /* pinned: the empty upper half of the cartridge (#1899) */
// Bogheart's leeches (#1639), out of his full bank (#1905).
#include <gb/gb.h>

#include "core/types.h"
#include "game/bog_leech.h"
#include "game/bogheart.h"
#include "game/enemy_ai.h"
#include "game/entity.h"
#include "game/player.h"
#include "game/puzzle_spawner.h"
#include "game/run_state.h"
#include "render/tiles.h"
#include "generated/enemies.h"

u8 bog_leeches_risen;

void bog_leeches_clear(void) BANKED {
    u8 i;
    entity_t *e = entities;
    for (i = 0; i < MAX_ENTITIES; ++i, ++e)
        if (e->type == ENT_ENEMY && (e->flags & EF_ACTIVE)
            && e->ai_data[0] == ENEMY_GLOAM_LEECH) {
            fx_spawn(SPR_FX_IMPACT, 5, e->x, e->y, 10);
            entity_kill(i);
        }
}

// A drained bladder's island raises a leech beside it (not on the hero).
void bog_leech_rise(u8 b) BANKED {
    u8 x = bog_bl_x[b], y = (u8)(bog_bl_y[b] + 2), idx;
    i16 dx = (i16)x * 8 - player.x, dy = (i16)y * 8 - player.y;
    if (bog_doom == 1) return;
    // BOG_LEECHES an act, not alive at once: a leech per drain fed the
    // hero ~20 kills a fight (Vampiric Sigil heals, Will XP) and took the
    // average tier from 5 to 17 wins of 40 (#1639 arena A/B).
    if (bog_leeches_risen >= BOG_LEECHES) return;
    if (dx > -32 && dx < 32 && dy > -32 && dy < 32) return;
    idx = enemy_spawn(ENEMY_GLOAM_LEECH, x, y);
    if (idx == 0xFF) return;
    ++bog_leeches_risen;
    entities[idx].hp = RUN_IS_EASY() ? BOG_LEECH_HP / 2 : BOG_LEECH_HP;
    // A summoned body: a coin at most, never a heart (puzzle_spawner's tag).
    // Untagged, the leeches were a heart farm: heroes healed 8x main's HP
    // and won 29 of 40 average-tier fights (#1639 arena).
    entities[idx].x_frac = SUMMON_COIN_TAG;
    fx_spawn(SPR_SHIELD_AURA, 5, (i16)x * 8, (i16)y * 8, 20);
}

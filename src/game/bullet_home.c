#pragma bank 68   /* pinned: banks 1-63 are full (CLAUDE.md) */
// A batted orb reaches its boss (#1904, #1910): one rule for every boss whose
// guard it can break. See bullet_kit.h.
#include <gb/gb.h>

#include "game/bullet_kit.h"
#include "game/golem_huge.h"
#include "game/hydra_heads.h"
#include "game/enemy_ai.h"
#include "game/frost_wyrm.h"
#include "game/wyrm_claws.h"
#include "game/unnamer_refuse.h"
#include "generated/enemies.h"

// The boss's own answer, by skin: a boss adds its case here.
u8 kit_bat_answer(const entity_t *e) {
    if (e->ai_data[0] != ENEMY_STONE_SENTINEL || !(e->ai_data[3] & 1)) return 0;
    switch (e->ai_data[2]) {
    case HYDRA_SKIN:                     // #1909: every head reels open, and it lands
        hydra_heads_reel();
        return 0;
    case WYRM_SKIN:
        if (WYRM_LIVE()) wyrm_core_home();
        return 0;
    case 8: return unnamer_batted((entity_t *)e);     // #1910: the Refusal
    default:
        return 0;
    }
}

u8 kit_bat_home(u8 i, u8 boss) BANKED {
    if (!kit_bat_answer(&entities[boss])) return 0;
    entity_kill(i);
    return 1;
}

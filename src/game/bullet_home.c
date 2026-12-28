#pragma bank 68   /* pinned: banks 1-63 are full (CLAUDE.md) */
// A batted orb reaches its boss (#1904, #1910): one rule for every boss whose
// guard it can break. See bullet_kit.h.
#include <gb/gb.h>

#include "game/bullet_kit.h"
#include "game/enemy_ai.h"
#include "game/frost_wyrm.h"
#include "game/wyrm_claws.h"
#include "generated/enemies.h"

u8 kit_bat_home(u8 shot, u8 boss) BANKED {
    entity_t *e = &entities[boss];
    (void)shot;
    if (e->ai_data[0] != ENEMY_STONE_SENTINEL || !(e->ai_data[3] & 1)) return 0;
    switch (e->ai_data[2]) {
    case WYRM_SKIN:
        if (WYRM_LIVE()) wyrm_core_home();
        break;
    }
    return 0;
}

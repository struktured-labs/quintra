#pragma bank 33

#include <gb/gb.h>
#include "core/types.h"
#include "game/dungeon_director.h"
#include "game/enemy_ai.h"
#include "game/entity.h"
#include "game/foyer_floor.h"
#include "game/run_state.h"
#include "generated/enemies.h"
#include "generated/stages.h"

// procgen clamps a stage foyer to 13..14 bodies (11 on Easy) as the gentle,
// no-elite introduction to a dungeon. new_monsters_post_spawn then despawns
// specialists over their per-room caps, which used to undercut that floor
// to as few as two bodies whenever a foyer's roll favoured them. In a foyer
// the extra specialist is replaced by an ordinary enemy at its own tile:
// the kind of the first ordinary enemy already in the room, or the stage
// pool's first ordinary kind when the roll was all specialists. Other rooms
// keep the plain despawn.

static u8 is_capped_specialist(u8 id) {
    return id == ENEMY_VEIL_MAGUS || id == ENEMY_ZAG_DART
        || id == ENEMY_HEX_WALKER || id == ENEMY_VAULT_HAND
        || id == ENEMY_BANE_BRUTE || id == ENEMY_FUSE_HURLER
        || id == ENEMY_LEYBEAM || id == ENEMY_SUN_BASILISK
        || id == ENEMY_NOX_BASILISK;
}

static u8 ordinary_kind(void) {
    u8 i, s;
    for (i = 0; i < MAX_ENTITIES; ++i)
        if ((entities[i].flags & EF_ACTIVE) && entities[i].type == ENT_ENEMY
            && !is_capped_specialist(entities[i].ai_data[0]))
            return entities[i].ai_data[0];
    s = run_state.bosses_beaten % N_STAGES;
    for (i = 0; i < stage_pool_n[s]; ++i)
        if (!is_capped_specialist(stage_pool_ids[s][i]))
            return stage_pool_ids[s][i];
    return 0xFF;
}

u8 foyer_replace_specialist(u8 slot) BANKED {
    u8 kind, tx, ty, idx;
    if (run_state.world_mode || !run_state.bosses_beaten
        || run_state_dungeon_local() != run_state_dungeon_entry_cell())
        return 0;
    kind = ordinary_kind();
    if (kind == 0xFF) return 0;
    tx = (u8)(FIX8_TO_INT(entities[slot].x) >> 3);
    ty = (u8)(FIX8_TO_INT(entities[slot].y) >> 3);
    entity_kill(slot);
    idx = enemy_spawn(kind, tx, ty);
    if (idx != 0xFF) dungeon_director_configure_initial(idx, slot);
    return 1;
}

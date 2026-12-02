#pragma bank 33
// Pack-leader guarantee. Kept out of procgen.c: bank 4 has little room.
//
// Procgen promotes one stable ordinal of every eligible pack of three or more
// to alpha. Later passes in the same room build can delete bodies: the
// post-spawn species caps (new_monsters_post_spawn) and a puzzle chamber
// clearing its footprint (rime_prepare). Either can take the alpha with it
// and leave a leaderless pack. Re-check after each of those passes.

#include <gb/gb.h>

#include "core/types.h"
#include "game/entity.h"
#include "game/pack_leader.h"

// Set by the ordinary-encounter branch of the room body (has_alpha); 0 for
// every other room. Cleared at the start of each room build.
u8 procgen_pack_leader_wanted;

void procgen_ensure_pack_leader(void) BANKED {
    u8 idx;
    u8 actual = 0;
    u8 first = 0xFF;
    entity_t *fallback;
    if (!procgen_pack_leader_wanted) return;
    for (idx = 0; idx < MAX_ENTITIES; ++idx) {
        if (entities[idx].type != ENT_ENEMY
            || !(entities[idx].flags & EF_ACTIVE)) continue;
        if (entities[idx].flags & (EF_ELITE | EF_ALPHA)) return;
        if (first == 0xFF) first = idx;
        actual++;
    }
    if (actual < 3) return;
    fallback = &entities[first];
    fallback->flags |= EF_ALPHA;
    fallback->palette = 0x06;
    fallback->hp = (u8)(fallback->hp << 1);
    fallback->damage = (u8)(fallback->damage + 1);
}

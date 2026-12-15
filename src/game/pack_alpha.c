#pragma bank 32
// Banks 1-31 are full; new files live in bank 32 and up.

#include <gb/gb.h>

#include "core/types.h"
#include "game/entity.h"
#include "game/pack_alpha.h"
#include "game/rare_enemy.h"
#include "game/enemy_curve.h"

void enemy_pack_promote_heir(void) BANKED {
    u8 i, n = 0;
    entity_t *heir = 0;
    for (i = 0; i < MAX_ENTITIES; ++i) {
        entity_t *e = &entities[i];
        if (e->type != ENT_ENEMY || !(e->flags & EF_ACTIVE)) continue;
        if (e->flags & (EF_ALPHA | EF_ELITE)) return;
        n++;
        if (!heir && !(e->flags & EF_RARE)) heir = e;
    }
    if (n < 3 || !heir) return;
    heir->flags |= EF_ALPHA;
    heir->palette = 0x06;
    heir->hp = ENEMY_HP_DOUBLE(heir->hp);
    heir->damage = (u8)(heir->damage + 1);
}

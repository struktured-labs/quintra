#pragma bank 68   /* pinned: banks 1-63 are full (CLAUDE.md) */
// See boss_fall.h.
#include <gb/gb.h>

#include "game/boss_doom.h"
#include "game/boss_fall.h"
#include "game/boss_floor.h"
#include "game/bullet_kit.h"
#include "game/entity.h"
#include "game/pickup.h"
#include "game/hexa_boss.h"
#include "render/tiles.h"

void boss_fall_clear(void) BANKED {
    u8 i;
    entity_t *e = entities;
    boss_hearts_left = HEARTS_UNLIMITED;
    boss_doom_cancel_now();
    boss_floor_clear_all();              // only while its flag is up: Briar
    boss_floor_live = 0;                 // Crown keeps her own bytes there
    CURTAIN_STOP();
    if (hexa_boss_active) return;        // her fall plays on her own bodies
    for (i = 0; i < MAX_ENTITIES; ++i, ++e)
        if (e->type == ENT_ENEMY && (e->flags & EF_ACTIVE)) {
            fx_spawn(SPR_FX_IMPACT, 4, (i16)FIX8_TO_INT(e->x), (i16)FIX8_TO_INT(e->y), 10);
            entity_kill(i);
        }
}

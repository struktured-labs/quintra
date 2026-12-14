#pragma bank 3
// Projectile suffix dispatcher. The always-mapped prefix scans ordinary
// rooms; once it finds a shot or visual effect, the rest of that same scan
// moves here so both hot updates are direct same-bank calls.

#include <gb/gb.h>

#include "core/types.h"
#include "game/entity.h"
#include "game/projectile.h"
#include "game/boss_projectile.h"

// Internal bank-3 entry point from projectile.c. It deliberately is not part
// of the cross-bank public API.
void projectile_update_one(entity_t *e, u8 idx);
void entity_update_nonprojectile(u8 idx);

static void fx_update_local(entity_t *e, u8 idx) {
    if (!e->state_timer) { entity_kill(idx); return; }
    e->state_timer--;
    if (e->ai_data[6] == PROJ_AUX_BEAM_TRAIL) {
        e->x += e->vx; e->y += e->vy;
    }
}

void entity_update_from(u8 start) BANKED {
    u8 i;
    entity_t *e=&entities[start];
    for (i = start; i < MAX_ENTITIES; ++i,++e) {
        if (!(e->flags & EF_ACTIVE)) continue;
        if (e->type == ENT_PROJECTILE) {
            // A boss shot goes straight to its update (#1166): through
            // projectile_update_one it paid that big function's frame
            // setup for its first test, the same EF_BOSS_PROJECTILE one.
            if (e->flags & EF_BOSS_PROJECTILE) boss_projectile_update(e, i);
            else projectile_update_one(e, i);
        }
        else if (e->type == ENT_FX)
            fx_update_local(e, i);
        else
            entity_update_nonprojectile(i);
    }
}

#pragma bank 34
// After a mid-run attack swap (#1767, solmar_swap.c): clear what the old
// attack hero left running in the room.

#include <gb/gb.h>

#include "core/types.h"
#include "game/entity.h"
#include "game/magic.h"
#include "game/picsean_vortex.h"
#include "game/player.h"
#include "game/projectile.h"
#include "game/solmar.h"
#include "game/wolfkin_max.h"

// The room is about to be redrawn for the new attack hero. End what the old
// one left running, as him: his MAX art (each art only cleans up its own), and
// his shots, whose tiles go with him. B tools and spells fly on.
void solmar_swap_settle(void) BANKED {
    u8 i, now = player.class_id;
    entity_t *e;
    if (!solmar_swap_from) return;
    player.class_id = (u8)(solmar_swap_from - 1);
    solmar_swap_from = 0;
    if (player.class_id == now) return;
    if (wolfkin_max_mode) wolfkin_max_cancel();
    picsean_vortex_abort = 1;
    picsean_vortex_tick();
    picsean_vortex_abort = 0;
    for (i = 0; i < MAX_ENTITIES; ++i) {
        e = &entities[i];
        if (e->type != ENT_PROJECTILE || !(e->flags & EF_PLAYER_PROJ)
            || (u8)(e->ai_data[6] - PROJ_AUX_BOOMERANG) <= 3
            || (!e->ai_data[6] && MAGIC_IS_SHOT(e))) continue;
        entity_kill(i);
    }
    player.class_id = now;
}

#pragma bank 34

#include "core/types.h"
#include "game/player.h"
#include "content.h"

// Apply the starter weapon's StatBoosts at class init (#676). Item effects
// otherwise run only on pickup (pickup.c), and a starter is never picked up,
// so Vespine's Stinger (+3 LCK) used to do nothing. A content test limits
// starter boosts to ATK/DEF/SPD/LCK within pickup.c's caps, so this is a
// plain add with no clamp or HUD toast. Leaf: it calls no other routine.
void player_apply_starter_boosts(void) BANKED {
    u8 i, k;
    for (i = 0; i < N_ITEMS; ++i) {
        const item_def_t *it = &items[i];
        if (it->id != player.starter_weapon) continue;
        for (k = 0; k < it->n_effects; ++k) {
            const effect_t *ef = &it->effects[k];
            if (ef->kind != EFFECT_STAT_BOOST) continue;
            switch (ef->d0) {
                case STAT_ATK: player.atk += ef->d1; break;
                case STAT_DEF: player.def += ef->d1; break;
                case STAT_SPD: player.spd += ef->d1; break;
                case STAT_LCK: player.lck += ef->d1; break;
            }
        }
        return;
    }
}

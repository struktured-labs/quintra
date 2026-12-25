#pragma bank 46   /* pinned: enemy_hexa.c's bank has no room */
// Hexa Dragmar's fairness shunt (enemy_hexa.c).
#include <gb/gb.h>

#include "core/types.h"
#include "game/hexa_boss.h"

// Three or more heads winding up together strike one after another.
void hexa_shunt(void) BANKED {
    u8 i, n = 0, min_t = 255, extra = 0;
    u8 ids[5];
    for (i = 0; i < 5; ++i) {
        if (hexa_limb_state[i] != HEXA_LIMB_TELEGRAPH) continue;
        if (hexa_limb_timer[i] < min_t) min_t = hexa_limb_timer[i];
    }
    for (i = 0; i < 5; ++i) {
        if (hexa_limb_state[i] != HEXA_LIMB_TELEGRAPH) continue;
        if ((u8)(hexa_limb_timer[i] - min_t) <= 6)
            ids[n++] = i;
    }
    if (n < 3) return;
    for (i = 2; i < n; ++i) {
        extra = (u8)(extra + 10);
        hexa_limb_timer[ids[i]] = (u8)(hexa_limb_timer[ids[i]] + extra);
    }
}

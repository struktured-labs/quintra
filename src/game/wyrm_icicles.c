#pragma bank 68   /* pinned: banks 1-63 are full (CLAUDE.md); 53 holds the wyrm */
// Rimeweaver's falling icicles (#1505), out of frost_wyrm.c for its bank.
#include <gb/gb.h>

#include "audio/floor_sfx.h"
#include "core/rng.h"
#include "game/entity.h"
#include "game/frost_wyrm.h"
#include "game/player.h"
#include "game/run_state.h"
#include "render/tiles.h"

void wyrm_icicles_drop(void) BANKED {
    u8 k, n = RUN_IS_EASY() ? 2 : 3;
    // Marks on the hero's row: one in Act I (and on Easy), a pair from
    // Act II, the whole row in Act IV. A row is escaped up or down.
    u8 aimed = RUN_IS_EASY() ? 1 : wy_act >= 3 ? 3 : wy_act >= 1 ? 2 : 1;
    for (k = 0; k < n; ++k) {
        if (wy_ic_t[k]) continue;
        if (k < aimed) {                 // on the hero's row: they must move
            u8 x = (u8)(player.x + 8);
            if (k == 1) x = x < 200 ? (u8)(x + 16) : (u8)(x - 32);
            else if (k == 2) x = x > 24 ? (u8)(x - 16) : (u8)(x + 32);
            wy_ic_x[k] = x;
            wy_ic_y[k] = (u8)(player.y + 12);
        } else {
            wy_ic_x[k] = (u8)(16 + (rng_next_u8() % 192u));
            wy_ic_y[k] = (u8)(64 + (rng_next_u8() & 63));
        }
        wy_ic_t[k] = RUN_IS_EASY() ? WY_ICICLE_TICKS * 3 / 2 : WY_ICICLE_TICKS;
        sfx_floor_wind();
    }
}

u8 wyrm_icicles_tick(void) BANKED {
    u8 k, hit = 0;
    for (k = 0; k < ICICLES; ++k) {
        if (!wy_ic_t[k]) continue;
        if ((wy_ic_t[k] & 7) == 0)
            fx_spawn(SPR_SHIELD_AURA, 2, (i16)wy_ic_x[k] - 4, (i16)wy_ic_y[k] - 4, 8);
        if (--wy_ic_t[k]) continue;
        fx_spawn(SPR_FX_IMPACT, 2, (i16)wy_ic_x[k] - 4, (i16)wy_ic_y[k] - 4, 12);
        sfx_floor_strike();
        {
            i16 dx = (i16)player.x + 8 - wy_ic_x[k], dy = (i16)player.y + 12 - wy_ic_y[k];
            if (dx > -9 && dx < 9 && dy > -9 && dy < 9) hit = 1;
        }
    }
    return hit;
}

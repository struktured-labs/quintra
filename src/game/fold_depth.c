#pragma bank 36
// Banks 1-34 are full or nearly so; new files live in bank 32 and up.
//
// Fold Star tendril depth N (#263, slice 1 of the fractal-tendril spec,
// docs/superpowers/specs/2026-11-27-fractal-tendril-variants.md §3.1, §3.6).
//
// N comes from the stage's content row (stage_fold_depth, Normal / Easy) and
// is fixed on the Fold Star's first update. Carmelo's call (2026-12-11):
// Normal N=2 on stages 3-5 and N=3 from stage 6; Easy stays at N=1. N >= 2
// blooms fractal tendrils (fold_bloom.c, slice 2).
#include <gb/gb.h>

#include "core/types.h"
#include "game/enemy_ai.h"
#include "game/entity.h"
#include "game/fold_depth.h"
#include "game/run_state.h"
#include "content.h"

// [stage][0 Normal, 1 Easy], from content/src/stages.rs. Kept in this bank:
// bank 0 has no room for another generated table.
static const u8 fold_depth_tab[N_STAGES][2] = STAGE_FOLD_DEPTH_INIT;

void fold_star_assign_depth(entity_t *e) BANKED {
    u8 stage = run_state.bosses_beaten;
    u8 n, fractal = 0, deep = 0, i;
    // Endless descent keeps the last stage's depth (spec §3.1).
    if (stage >= N_STAGES) stage = N_STAGES - 1;
    n = fold_depth_tab[stage][RUN_IS_EASY() ? 1 : 0];
    // Per-room cap (§3.6 rule 4): at most two fractal Fold Stars, at most
    // one of them at N=3. Extras are demoted, never despawned, so room
    // population and room-clear counts do not move.
    for (i = 0; i < MAX_ENTITIES; ++i) {
        entity_t *o = &entities[i];
        u8 d;
        if (o == e || !(o->flags & EF_ACTIVE) || o->type != ENT_ENEMY
            || o->ai_data[0] != ENEMY_FOLD_STAR) continue;
        d = FOLD_DEPTH(o);
        if (d >= 2) fractal++;
        if (d == 3) deep++;
    }
    if (n >= 2 && fractal >= FOLD_MAX_FRACTAL) n = 1;
    if (n == 3 && deep) n = 2;
    e->ai_data[5] = (u8)(FOLD_DEPTH_SET | (n << 1));
}

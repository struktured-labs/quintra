#pragma bank 32   /* pinned: finale_acts.c, which held the old volleys */
// The Blood Hydra's curtains (#1766), on the shared bullet kit.
//
// The coil lies under the north wall, so the heart throws fans down the
// arena, never rings: half of a ring would fly into the wall. A fan goes out
// in two staggered waves, the second through the first one's gaps, and the
// hero always stands on a gap of the first. In Act III the heart's artery
// swings a hose of shards from side to
// side. Two heads fewer draw 14 fewer OBJ, so each act has room for more.
// Spec: docs/superpowers/specs/2026-12-25-bullet-kit.md
#include <gb/gb.h>

#include "game/boss_phase.h"
#include "game/bullet_kit.h"
#include "game/entity.h"
#include "game/hydra_bar.h"
#include "game/hydra_heads.h"
#include "game/hydra_huge.h"
#include "game/boss_rush.h"
#include "game/run_state.h"
#include "game/spawn_reach.h"
#include "render/tiles.h"

// #1909: one of the four beats is the heart's; the other three are the heads'
// own attacks, or their stumps' (hydra_heads.c). A beat waits while a bite is
// marked, and a bite while a beat waits, so the two take turns.
//
// Beats: {what, style or the head's stronger form, count, step or period,
// pause}. The heads' pauses count their warning.
#define FAN   0u   // `count` bullets `step` apart, centred on the hero
#define HOSE  2u   // a stream that swings (`step` = its period)
#define HEAD  4u   // + the head
// Four to an act. Flat: one small multiply (bank 32 is nearly full).
static const u8 beats[16][5] = {
    { HEAD | HY_LANCE, 0, 0, 0, 110 }, { FAN,  KIT_SHARD,   6, 3,  96 },
    { HEAD | HY_BLOOM, 0, 0, 0, 110 }, { HEAD | HY_TUSK, 0, 0, 0, 130 },
    // The Lance's stump, through the orb still in the air.
    { HEAD | HY_BLOOM, 0, 0, 0,  70 }, { HEAD | HY_LANCE, 0, 0, 0, 100 },
    { FAN,  KIT_DIAMOND, 8, 2,  96 }, { HEAD | HY_TUSK, 1, 0, 0, 150 },
    { HEAD | HY_BLOOM, 1, 0, 0,  80 }, { HEAD | HY_LANCE, 0, 0, 0,  90 },
    { HOSE, KIT_SHARD,  24, 5, 150 }, { HEAD | HY_TUSK, 0, 0, 0, 120 },
    // The chain: a fan of lances, a pearl, an orb that shoots; then a rest.
    { HEAD | HY_LANCE, 1, 0, 0,  70 }, { HEAD | HY_TUSK, 0, 0, 0,  60 },
    { HEAD | HY_BLOOM, 2, 0, 0, 150 }, { FAN,  KIT_BLADE | KIT_PETAL, 8, 2, 96 },
};

// Easy, Boss Rush and the descent: no stronger forms, no chain.
static u8 calm(void) {
    return RUN_IS_EASY() || rush_active || run_state.bosses_beaten >= BOSSES_TO_WIN;
}

u8 hydra_volley(entity_t *e) BANKED {
    const u8 *b = beats[(u8)((u8)(boss_act << 2) | (e->ai_data[5] & 3u)) & 15u];
    u8 x = (u8)(e->x + 12), y = (u8)(e->y + 12), a, i;
    // Bloodtide's omen has no bullets.
    if (SCRATCH_DOOM[0] || hy_reel || !kit_ready()) return 30;
    for (i = 0; i < 3; ++i) {
        a = hh_head(i)[HH_HS];
        if (a == HH_AIM || a == HH_LUNGE || a == HH_BITE) break;
    }
    if (hy_att || i < 3) {
        hy_wants = 1;
        return 6;
    }
    hy_wants = 0;
    e->ai_data[5]++;
    kit_damage = 1;
    a = kit_aim(x, y);
    switch (b[0]) {
    case FAN:
        // An even count leaves the hero on a gap, an odd one flies through
        // the gaps of the wave before it.
        kit_ring(x, y, a, b[3], b[2], b[1]);
        break;
    case HOSE:
        kit_stream.left = b[2];
        kit_stream.period = b[3];
        kit_stream.t = 24;                 // the warning
        kit_stream.angle = (u8)(a - 6u);
        kit_stream.turn = 2;
        kit_stream.arms = 1;
        kit_stream.style = b[1] | KIT_WEAVE;
        fx_spawn(SPR_FX_IMPACT, 5, x, y, 20);
        break;
    default:
        if (!hydra_attack(b[0] & 3u, calm() ? 0 : b[1])) return 20;
        if (calm() && b[4] < 110u) return 110;
    }
    return b[4];
}

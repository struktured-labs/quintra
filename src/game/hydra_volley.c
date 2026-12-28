#pragma bank 71   /* pinned: beside hydra_heads.c; bank 32 had no room left */
// The Blood Hydra's curtains (#1766), on the shared bullet kit.
//
// The coil lies under the north wall, so the heart throws fans down the
// arena, never rings: half of a ring would fly into the wall. The hero always
// stands on a gap of a fan. In Act III the heart's artery swings a hose of
// shards from side to side instead.
// Spec: docs/superpowers/specs/2026-12-25-bullet-kit.md
#include <gb/gb.h>

#include "game/boss_phase.h"
#include "game/bullet_kit.h"
#include "game/entity.h"
#include "game/hydra_bar.h"
#include "game/hydra_heads.h"
#include "game/hydra_huge.h"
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
// Four to an act. Flat: one small multiply.
static const u8 beats[16][5] = {
    { HEAD | HY_LANCE, 0, 0, 0,  80 }, { FAN,  KIT_SHARD,   8, 2,  70 },
    { HEAD | HY_BLOOM, 0, 0, 0,  80 }, { HEAD | HY_TUSK, 0, 0, 0,  90 },
    // The Lance's stump, through the orb still in the air.
    { HEAD | HY_BLOOM, 0, 0, 0,  60 }, { HEAD | HY_LANCE, 0, 0, 0,  70 },
    { FAN,  KIT_DIAMOND, 8, 2,  60 }, { HEAD | HY_TUSK, 1, 0, 0, 110 },
    { HEAD | HY_BLOOM, 1, 0, 0,  60 }, { HEAD | HY_LANCE, 0, 0, 0,  60 },
    { HOSE, KIT_SHARD,  24, 5, 140 }, { HEAD | HY_TUSK, 0, 0, 0,  70 },
    // The chain: a fan of lances, a pearl, an orb that shoots; then a rest.
    { HEAD | HY_LANCE, 1, 0, 0,  50 }, { HEAD | HY_TUSK, 0, 0, 0,  50 },
    { HEAD | HY_BLOOM, 2, 0, 0, 130 }, { FAN,  KIT_BLADE | KIT_PETAL, 8, 2, 70 },
};

u8 hydra_volley(entity_t *e) BANKED {
    const u8 *b = beats[(u8)((u8)(boss_act << 2) | (e->ai_data[5] & 3u)) & 15u];
    u8 x = (u8)(e->x + 12), y = (u8)(e->y + 12), a, i;
    // Bloodtide's omen has no bullets.
    if (SCRATCH_DOOM[0] || hy_reel || !kit_ready()) {
        hy_wave = 0;
        return 30;
    }
    if (hy_wave) {
        // Through the gaps of the first, and so through whoever stayed in one.
        kit_damage = 1;
        kit_ring(x, y, hy_wave_a, b[3], (u8)(b[2] - 1u), b[1]);
        hy_wave = 0;
        e->ai_data[5]++;
        return 60;
    }
    for (i = 0; i < 3; ++i) {
        a = hh_head(i)[HH_HS];
        if (a == HH_AIM || a == HH_LUNGE || a == HH_BITE) break;
    }
    if (hy_att || (i < 3 && !hy_fury)) {
        hy_wants = 1;
        return 6;
    }
    hy_wants = 0;
    // The Lance (its stump) answers a batted pearl, out of turn.
    if (hy_answer) {
        hy_answer = 0;
        if (hydra_attack(HY_LANCE, boss_act >= 3)) return 70;
    }
    e->ai_data[5]++;
    a = beats[(u8)((u8)(boss_act << 2) | (e->ai_data[5] & 3u)) & 15u][0];
    hy_next = a & HEAD ? (u8)((a & 3u) + 1u) : 0;
    if (hy_fury && b[0] != (HEAD | HY_LANCE)) hy_answer = 1;
    kit_damage = 1;
    a = kit_aim(x, y);
    // The heart's fans and hose are for a fury. They caught average players four
    // times as often as skilled ones, the Lance both alike: so it has the beat.
    if (!(b[0] & HEAD) && !hy_fury && !hydra_calm()) {
        if (!hydra_attack(HY_LANCE, 0)) return 20;
        return 100;
    }
    switch (b[0]) {
    case FAN:
        // An even count leaves the hero on a gap.
        kit_ring(x, y, a, b[3], b[2], b[1]);
        if (hy_fury) {
            hy_wave = 1;
            hy_wave_a = a;
            e->ai_data[5]--;             // the same beat again
            return HY_WAVE;
        }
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
        if (!hydra_attack(b[0] & 3u, hydra_calm() ? 0 : b[1])) return 20;
        if (hydra_calm() && b[4] < 110u) return 110;
    }
    return hy_fury ? (u8)(b[4] >> 1) : b[4];
}

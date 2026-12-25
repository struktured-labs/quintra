#pragma bank 32   /* pinned: finale_acts.c, which held the old volleys */
// The Blood Hydra's curtains (#1766), on the shared bullet kit.
//
// The coil lies under the north wall, so the heart throws fans down the
// arena, never rings: half of a ring would fly into the wall. A fan goes out
// in two staggered waves, the second through the first one's gaps, and the
// hero always stands on a gap of the first. The heads spit their own bolts,
// and in Act III the heart's artery swings a hose of shards from side to
// side. Two heads fewer draw 14 fewer OBJ, so each act has room for more.
// Spec: docs/superpowers/specs/2026-12-25-bullet-kit.md
#include <gb/gb.h>

#include "game/boss_phase.h"
#include "game/bullet_kit.h"
#include "game/entity.h"
#include "game/hydra_bar.h"
#include "game/hydra_huge.h"
#include "game/spawn_reach.h"
#include "render/tiles.h"

// Beats: {what, style, count, step or period, pause}.
#define FAN   0u   // `count` bullets `step` apart, centred on the hero
#define HOSE  2u   // a stream that swings (`step` = its period)
#define SPIT  3u   // every living head, not point-blank
#define SPEW  4u   // the heart: a big slow one, straight at the hero
// Four to an act. Flat: one small multiply (bank 32 is nearly full).
static const u8 beats[16][5] = {
    { SPIT, KIT_BOLT,    0, 0, 74 }, { FAN,  KIT_SHARD,   6, 3, 96 },
    { SPIT, KIT_BOLT,    0, 0, 74 }, { FAN,  KIT_STAR,    6, 3, 96 },
    { SPIT, KIT_BOLT,    0, 0, 60 }, { FAN,  KIT_DIAMOND, 8, 2, 30 },
    { FAN,  KIT_DIAMOND, 7, 2, 96 }, { FAN,  KIT_SHARD,   6, 3, 80 },
    { HOSE, KIT_SHARD,  24, 5, 150 }, { SPEW, KIT_ORB,    0, 0, 70 },
    { FAN,  KIT_STAR,    8, 2, 32 }, { FAN,  KIT_STAR,    7, 2, 100 },
    { FAN,  KIT_BLADE | KIT_PETAL, 8, 2, 28 }, { FAN,  KIT_BLADE, 7, 2, 90 },
    { SPEW, KIT_CARRIER, 0, 0, 90 }, { HOSE, KIT_STAR,   24, 5, 190 },
};

u8 hydra_volley(entity_t *e) BANKED {
    const u8 *b = beats[(u8)((u8)(boss_act << 2) | (e->ai_data[5] & 3u)) & 15u];
    u8 x = (u8)(e->x + 12), y = (u8)(e->y + 12), a, i, hx, hy;
    const u8 *h;
    // Bloodtide's omen has no bullets.
    if (SCRATCH_DOOM[0] || !kit_ready()) return 30;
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
    case SPEW:
        kit_shot(x, y, a, b[1]);
        break;
    default:
        for (i = 0; i < 3; ++i) {
            h = hh_head(i);
            if (h[HH_HS] == HH_DEAD || (hb_close & (u8)(1u << i))) continue;
            hx = (u8)(h[HH_HX] + 8u);
            hy = (u8)(h[HH_HY] + 12u);
            kit_shot(hx, hy, kit_aim(hx, hy), b[1]);
        }
    }
    return b[4];
}

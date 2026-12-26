#pragma bank 61   /* pinned: enemy_boss_volley.c's bank has no room */
// The Sun Golem's rays and sun shards (#1766), on the shared bullet kit.
//
// The statue stands under the north wall, so its heart throws fans down the
// arena, never rings. The fists take most of the sprites: 14 bullets fit
// beside three or four of them, ten once Act IV's giant is about. A beat waits
// until at most one fist is off its rest; the fists wait for nothing. None while a fusion or a Judgment is called for. Spec:
// docs/superpowers/specs/2026-12-25-bullet-kit.md
#include <gb/gb.h>

#include "game/boss_phase.h"
#include "game/bullet_kit.h"
#include "game/entity.h"
#include "game/golem_fuse.h"
#include "game/player.h"
#include "game/run_state.h"
#include "render/tiles.h"

// {style, count, step, pause}. No step: a hose of `count`, turning back every
// eight. A count of 1: a sun, big and slow, thrown past the hero to burst
// beside them. step * (count - 1) is even in every fan, so its gap is centred
// on the hero: 22 degrees each way at step 4, 11 at step 2, and the aim itself
// can be 11 off, so a step-2 fan has to be woven.
static const u8 beats[16][4] = {
    { KIT_SHARD, 8, 2, 34 }, { KIT_SHARD, 7, 2, 170 },
    { KIT_NEEDLE, 4, 4, 120 }, { KIT_STAR | KIT_PETAL, 8, 2, 170 },
    { KIT_SHARD | KIT_PETAL, 8, 2, 170 }, { KIT_STAR, 8, 2, 170 },
    { KIT_NEEDLE, 4, 4, 130 }, { KIT_ORB, 1, 1, 180 },
    { KIT_NEEDLE, 4, 4, 130 }, { KIT_DIAMOND, 8, 0, 180 },
    { KIT_SHARD, 6, 4, 170 }, { KIT_ORB, 1, 1, 180 },
    { KIT_BLADE | KIT_PETAL, 6, 4, 150 }, { KIT_NEEDLE, 4, 4, 120 },
    { KIT_CARRIER, 1, 1, 200 }, { KIT_STAR, 6, 4, 150 },
};

u8 golem_volley(entity_t *e) BANKED {
    const u8 *b = beats[(u8)((u8)(boss_act << 2) | (e->ai_data[5] & 3u)) & 15u];
    u8 x = (u8)(e->x + 12), y = (u8)(e->y + 12), a, close;
    // Under 8 is no tell, so a wait makes no sound.
    if (sg_call || sg_fuse || golem_fists_moving() > 1u || !kit_ready()) return 7;
    e->ai_data[5]++;
    kit_damage = 1;
    a = kit_aim(x, y);
    // Beside the statue no gap of a full fan is as wide as a hero.
    close = (u8)((u8)(player.x + 8) - x + 60u) < 120u && (u8)(player.y + 12) < (u8)(y + 48u);
    if (close) {
        kit_ring(x, y, a, 6, 4, KIT_SHARD);
    } else if (b[2]) {
        kit_ring(x, y, b[1] == 1u ? (u8)(a + 4u) : a, b[2], b[1], b[0]);
    } else {
        kit_stream.left = b[1];
        kit_stream.period = 8;
        kit_stream.t = 24;                 // the warning
        kit_stream.angle = (u8)(a - 7u);
        kit_stream.turn = 2;
        kit_stream.arms = 1;
        kit_stream.style = b[0] | KIT_WEAVE;
        fx_spawn(SPR_FX_IMPACT, 5, x, y, 20);
    }
    return RUN_IS_EASY() && b[3] < 220u ? (u8)(b[3] + 35u) : b[3];
}

#pragma bank 59
// Briar Crown's thorns and petals (#1766), on the shared bullet kit, in place
// of her old aimed three-dart fan: needles are thorns, stars are rose petals.
//
// The rests stay rests. briar_crown.c asks for no volley from the lunge's
// tell to the end of the snag, winded, in the Last Bloom or in the Doom's
// omen, and as the crown opens it calls off what is on its way (hush).
// Spec: docs/superpowers/specs/2026-12-25-bullet-kit.md
#include <gb/gb.h>

#include "game/boss_phase.h"
#include "game/briar_crown.h"
#include "game/bullet_kit.h"
#include "game/entity.h"
#include "game/player.h"
#include "game/run_state.h"

// {style, count, step, pause}, four to an act. An even count puts a gap on
// the hero or right beside them, an odd one sends its middle at them, and a
// count that closes the circle is a ring with kit_ring's gap. (Below half
// health boss_volley_tick takes 18 off a pause.) Act III shares the frame with
// the Pollen Storm's eight grains, so its beats are lighter: test_perf_survey
// times it.
static const u8 beats[64] = {
    KIT_NEEDLE,           3, 3, 56,   KIT_STAR,             6, 4, 70,
    KIT_NEEDLE,           3, 3, 56,   KIT_STAR | KIT_PETAL, 8, 3, 78,
    KIT_SHARD,            5, 3, 52,   KIT_STAR | KIT_PETAL, 8, 3, 72,
    KIT_NEEDLE,           3, 3, 48,   KIT_BLADE,            6, 3, 72,
    KIT_STAR | KIT_PETAL, 11, 3, 80,  KIT_NEEDLE,           3, 3, 48,
    KIT_ORB,              1, 0, 76,   KIT_SHARD,            5, 3, 60,
    KIT_BLADE | KIT_PETAL, 8, 3, 64,  KIT_NEEDLE,           5, 3, 48,
    KIT_CARRIER,          1, 0, 80,   KIT_STAR | KIT_PETAL, 16, 2, 72
};
#define THORN_NEAR 56u
u8 br_beat;                      // the beat in the act's four

u8 briar_beat(entity_t *e) BANKED {
    const u8 *b;
    u8 x = (u8)(e->x + 12), y = (u8)(e->y + 8), n, k, step;
    if (!kit_ready()) return 40;
    b = beats + (u8)((u8)(boss_act << 4) | (u8)((br_beat++ & 3u) << 2));
    k = b[0];
    n = b[1];
    step = b[2];
    kit_damage = BR_HIT;
    // A rosebud bursts, so never while she coils: the coil outlasts its fuse,
    // so one sent before it is spent by the tell or the omen. The Last Bloom
    // follows no coil: none on the way to it either.
    if (n == 1 && (e->state == 1 || br_unwinds == BR_LAST_EVERY - 1)) {
        k = KIT_STAR;
        n = 6;
        step = 3;
    }
    // A thorn covers the reach of a player's eye (21 ticks) in 47 px. With the
    // hero nearer than that she throws petals, which take twice as long.
    if (k == KIT_NEEDLE
        && (u8)((u8)player.x + (8u + THORN_NEAR) - x) < 2u * THORN_NEAR
        && (u8)((u8)player.y + (12u + THORN_NEAR) - y) < 2u * THORN_NEAR) k = KIT_STAR;
    // Easy: wider lanes, two bullets fewer. (A ring widens its own gap.)
    if (RUN_IS_EASY() && (u8)(n * step) < 32u) {
        ++step;
        if (n > 3) n -= 2;
    }
    kit_ring(x, y, kit_aim(x, y), step, n, k);
    return b[3];
}

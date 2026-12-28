#pragma bank 45   /* pinned: the other curtain banks have no room */
// Hexa Dragmar's curtains (#1765): what falls. See hexa_curtain.h.
#include <gb/gb.h>

#include "core/types.h"
#include "game/bullet_kit.h"
#include "game/entity.h"
#include "game/hexa_curtain.h"
#include "game/run_state.h"

static u8 row;

#define HEART 0
#define NEAR 1
#define SECOND 2
// One beat: when, from where, a ring or fan (kit_ring) aimed `off` of a turn
// (32) beside the hero. A closed ring (16 bullets, 2 apart) keeps its gap at
// that angle; a fan of 7 has a bullet on the line and one of 6 straddles it,
// so the two together are woven by half a step, not outrun. No bullets and a
// style: a stream (streams[off]). Neither: the curtain is over.
typedef struct { u8 at, src, style, n, off; } beat_t;
static const beat_t beats[] = {
    // I: odd and even fans from the nearest head.
    { 30, NEAR, KIT_DIAMOND, 7, 0 }, { 54, NEAR, KIT_DIAMOND, 6, 0 },
    { 78, NEAR, KIT_DIAMOND, 7, 0 }, { 102, NEAR, KIT_DIAMOND, 6, 0 },
    { 126, NEAR, KIT_ORB, 1, 0 },        // #1914: and a big one behind them
    { 150, 0, 0, 0, 0 },
    // I: two rings of stars from the heart, their gaps on either side.
    { 30, HEART, KIT_STAR, 16, 4 }, { 74, HEART, KIT_STAR, 16, 28 },
    { 190, 0, 0, 0, 0 },
    // II: two heads cross their fans.
    { 30, NEAR, KIT_BLADE, 5, 0 }, { 46, SECOND, KIT_DIAMOND, 5, 0 },
    { 78, NEAR, KIT_BLADE, 6, 0 }, { 94, SECOND, KIT_DIAMOND, 6, 0 },
    { 118, NEAR, KIT_ORB, 1, 0 }, { 134, SECOND, KIT_ORB, 1, 0 },
    { 150, 0, 0, 0, 0 },
    // II: a double helix from the heart (streams[0]).
    { 30, HEART, 1, 0, 0 }, { 200, 0, 0, 0, 0 },
    // III: petal rings with a fast fan between them, open down the middle.
    { 30, HEART, KIT_STAR | KIT_PETAL, 16, 4 }, { 74, NEAR, KIT_BOLT, 4, 0 },
    { 110, HEART, KIT_STAR | KIT_PETAL, 16, 28 }, { 200, 0, 0, 0, 0 },
    // III: the helix, faster (streams[1]), and fans across it.
    { 30, HEART, 1, 0, 1 }, { 90, NEAR, KIT_BLADE, 5, 0 },
    { 130, NEAR, KIT_BLADE, 6, 0 }, { 200, 0, 0, 0, 0 },
    // The open heart: a layered spiral (streams[2]).
    { 30, HEART, 1, 0, 2 }, { 190, 0, 0, 0, 0 },
    // The open heart: petal rings of blades, one on the other.
    { 30, HEART, KIT_BLADE | KIT_PETAL, 16, 4 },
    { 64, HEART, KIT_BLADE | KIT_PETAL, 16, 28 },
    { 98, HEART, KIT_BLADE | KIT_PETAL, 16, 4 }, { 170, 0, 0, 0, 0 },
};
static const u8 first[8] = { 0, 6, 9, 16, 18, 22, 26, 28 };
u8 hexa_curtain_beat(u8 t) BANKED {
    u8 k;
    const beat_t *b;
    if (t == HC_WARN) row = first[hexa_curtain_n];
    b = &beats[row];
    if (t < b->at) return 1;
    ++row;
    k = b->n;
    if (k) {
        hexa_curtain_aim(b->src);
        // Easy opens a fan by half again; its rings have a wider gap already.
        kit_ring(hc_x, hc_y, (u8)(hc_a + b->off),
                 k < 16 && RUN_IS_EASY() ? 3 : 2, k, b->style);
        return 1;
    }
    if (b->style) {
        hexa_curtain_stream(b->off);
        return 1;
    }
    return 0;
}

#pragma bank 23   /* pinned: see bullet_kit.h for the kit's banks */
// The bullet kit's patterns (#1766): see bullet_kit.h.
#include <gb/gb.h>
#include <string.h>

#include "audio/sfx.h"
#include "game/boss_phase.h"
#include "game/bullet_kit.h"
#include "game/run_state.h"
#include "render/tiles.h"

kit_stream_t kit_stream;

void kit_stream_tick(u8 x, u8 y) BANKED {
    if (!kit_stream.left || --kit_stream.t) return;
    kit_stream.t = kit_stream.period;
    if (kit_stream.style & KIT_AIMED) {
        // Once, at the first shot: one step aside clears the whole line.
        kit_stream.style &= (u8)~KIT_AIMED;
        kit_stream.angle = kit_aim(x, y);
    }
    kit_shot(x, y, kit_stream.angle, kit_stream.style);
    if (kit_stream.arms > 1u) kit_shot(x, y, (u8)(kit_stream.angle + 16u), kit_stream.style);
    if (!(--kit_stream.left & 7u) && (kit_stream.style & KIT_WEAVE))
        kit_stream.turn = (u8)-kit_stream.turn;
    kit_stream.angle += kit_stream.turn;
    sfx_play(SFX_TICK);
}

// By act: the stream (left, period, t, angle, turn, arms, style; 24 ticks of
// warning), then the petal burst's style and the big shot that leads it.
// Needles; needles; a double helix of diamonds; a layered spiral of stars.
static const u8 dusk_act[4][9] = {
    {  3, 10, 24, 0, 0, 1, KIT_NEEDLE | KIT_AIMED, KIT_STAR | KIT_PETAL, KIT_SHARD },
    {  3,  9, 24, 0, 0, 1, KIT_NEEDLE | KIT_AIMED, KIT_BLADE | KIT_PETAL, KIT_CARRIER },
    { 14,  8, 24, 0, 3, 2, KIT_DIAMOND | KIT_WEAVE, KIT_STAR | KIT_PETAL, KIT_ORB },
    { 20,  6, 24, 0, 5, 2, KIT_STAR, KIT_BLADE | KIT_PETAL, KIT_CARRIER },
};

u8 kit_dusk_volley(entity_t *e) BANKED {
    u8 x = (u8)(e->x + 8), y = (u8)(e->y + 12), a, side, n, lead;
    const u8 *d = dusk_act[boss_act & 3u];
    if (!kit_ready()) return 60;
    kit_damage = 1;
    a = kit_aim(x, y);
    if (++e->ai_data[5] & 1u) {
        memcpy(&kit_stream, d, sizeof(kit_stream));
        kit_stream.angle = (u8)(a + 8u);
        fx_spawn(SPR_FX_IMPACT, 5, x, y, 20);
        return 80;
    }
    // Its gap opens to one side of the hero, never on them. Every other
    // burst sends a pearl to bat back down an open lane, ten others round it.
    side = 28;
    n = 16;
    lead = d[8];
    if (e->ai_data[5] & 2u) { side = 16; n = 10; lead = KIT_PEARL; }
    kit_ring(x, y, (u8)(a + side), 2, n, d[7]);
    kit_shot(x, y, a, lead);
    return 60;
}

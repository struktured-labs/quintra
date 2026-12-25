#pragma bank 59   /* pinned: see bullet_kit.h for the kit's banks */
// The bullet kit in ordinary rooms (#1766). A monster's shot brings company:
// one idea a stage, thin in stage 1 and thick by stage 9. Everything is one
// row of a table; a stage is two rows, each with its own beat. Easy keeps its
// single shots.
// bullet_joins.c says which shots.
#include <gb/gb.h>

#include "game/bullet_kit.h"
#include "game/run_state.h"

// Every `every`th shot: `n` bullets `step` apart (32 a turn), centred on the
// line to the hero. An even count leaves that line open with a bullet each
// side, so none closes a gap the hero stands in. A row of one flies down the
// line itself: only behind a shot that was aimed at the hero too.
// {every, step, n, style}, two rows a stage.
static const u8 rules[72] = {
    3, 0, 1, KIT_DIAMOND, 0, 0, 0, 0,                 // Crystal: a slow gem behind the shot
    2, 8, 2, KIT_STAR,    0, 0, 0, 0,                 // Verdant: pollen drifts wide
    2, 6, 2, KIT_BOLT,    5, 0, 1, KIT_NEEDLE,        // Ember: sparks, now and then a hot one
    1, 8, 2, KIT_DIAMOND, 4, 0, 1, KIT_NEEDLE,        // Frost: hail, and an icicle
    2, 4, 4, KIT_STAR | KIT_PETAL, 4, 8, 2, KIT_DIAMOND,   // Mire: spores at two speeds
    1, 6, 2, KIT_SHARD,   3, 0, 1, KIT_NEEDLE,        // Shadow: crescents (step 1), a thrown knife
    1, 6, 2, KIT_BOLT,    4, 4, 6, KIT_STAR,          // Golden: rays, and a sunburst
    1, 6, 2, KIT_BLADE,   3, 4, 4, KIT_SHARD | KIT_PETAL,  // Bloodmoon: blades over crescents
    1, 6, 2, KIT_SHARD,   3, 3, 6, KIT_DIAMOND | KIT_PETAL // Void: a layered fan
};

u8 kit_beat[2];                  // shots since each row last fired (tests)

void kit_echo(u8 idx, u8 actor) BANKED {
    const u8 *r;
    entity_t *e;
    u8 x, y, a, k;
    if (!kit_joins(actor)) return;
    e = &entities[idx];
    x = (u8)(e->x + 3);
    y = (u8)(e->y + 3);
    kit_damage = e->damage;
    a = kit_aim(x, y);
    r = rules + (u8)(run_state.bosses_beaten << 3);
    for (k = 0; k < 2; ++k, r += 4) {
        if (!*r || ++kit_beat[k] < *r) continue;
        kit_beat[k] = 0;
        if (r[2] > 1 || kit_aimed(e)) kit_ring(x, y, a, r[1], r[2], r[3]);
    }
}

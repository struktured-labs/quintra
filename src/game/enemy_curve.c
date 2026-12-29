#pragma bank 41

// The enemy side of the #1268 difficulty curve. Tables in stat_curve.h.

#include <gb/gb.h>

#include "core/types.h"
#include "game/boss_rush.h"
#include "game/enemy_curve.h"
#include "game/entity.h"
#include "game/dungeon_director.h"
#include "game/room.h"
#include "game/procgen.h"
#include "game/run_state.h"
#include "game/stat_curve.h"
#include "enemies.h"
#include "game/pickup.h"

static u8 stage_index(void) {
    u8 s = run_state.bosses_beaten;
    return (s > 8) ? 8 : s;            // the post-win descent holds stage 9
}

u8 enemy_curve_hp(u8 hp) BANKED {
    static const u8 quarters[9] = STAGE_HP_QUARTERS;
    u8 q = quarters[stage_index()];
    u16 scaled;
    // Easy is a coarse assist: it keeps the early softening, not the ramp.
    if (q > 4 && RUN_IS_EASY()) q = 4;
    scaled = (u16)(((u16)hp * q + 2) >> 2);
    if (scaled == 0) scaled = 1;
    return (scaled > 255) ? 255 : (u8)scaled;
}

static u8 sat_add(u8 a, u8 b) {
    u16 s = (u16)a + b;
    return (s > 255) ? 255 : (u8)s;
}

void enemy_curve_room_body(u8 idx) BANKED {
    u8 depth = run_state.bosses_beaten;
    u8 hp;
    if (depth > 24) depth = 24;
    hp = enemy_curve_hp(entities[idx].hp);
    hp = sat_add(hp, (u8)(1 + (depth >> 1)));
    // Normal Stage 1 enemies need one additional clean hit so its increased
    // population does not remain a crowd of paper targets. Boss setup never
    // passes through this ordinary-encounter hook.
    if (depth == 0 && !RUN_IS_EASY()) hp = sat_add(hp, 1);
    if (room_encounter_kind != ENCOUNTER_SKIRMISH && !RUN_IS_EASY())
        hp = sat_add(hp, 1);
    entities[idx].hp = hp;
}

void enemy_curve_elite_hp(u8 idx) BANKED {
    u8 hp = entities[idx].hp;
    entities[idx].hp = RUN_IS_EASY()
        ? sat_add(hp, (u8)((hp + 1) >> 1)) : ENEMY_HP_DOUBLE(hp);
}

u8 enemy_curve_wave_hp(u8 hp, u8 bonus) BANKED {
    return sat_add(enemy_curve_hp(hp), bonus);
}

// A body turning into another species keeps what it had on top of its own
// curved base (depth, elite doubling), now on the new species' curved base.
// At a 1x stage this is the old additive delta; a negative one clamps to 0.
u8 enemy_curve_retheme_hp(u8 hp, u8 was_hp, u8 to_hp) BANKED {
    u8 base = enemy_curve_hp(was_hp);
    return sat_add(enemy_curve_hp(to_hp), (u8)(hp > base ? hp - base : 0));
}

u8 enemy_curve_hit_bonus(void) BANKED {
    static const u8 bonus[9] = STAGE_HIT_BONUS;
    // Easy, and the Colossus arena: a Colossus carries its own per-stage
    // boss_dmg_bonus, and the combined sweep with #1276's lower max HP made
    // the stage 6-9 fights lopsided with both.
    if (RUN_IS_EASY()) return 0;
    // #1910: in Boss Rush, The Unnamer's shots cost at least a whole heart. A
    // rush kit's DEF turned all of them into half-hearts, and his own blows
    // are capped already: the pilot won 14 of 15 fights at either skill.
    if (procgen_current_room_is_boss)
        return rush_active && run_state.bosses_beaten == 8 ? RUSH_UNNAMER_HIT_BONUS : 0;
    return bonus[stage_index()];
}

// #1660: from Shadow Keep on the late hit floor makes every Orc charge cost
// two hearts, and in the Golden Temple's first rooms 144 of 167 Orc hits on
// the hero landed mid-charge. A charge keeps the heading it locked at the
// wind-up, so while that floor applies an Orc winds up longer: more time to
// leave the lane. Stages 1-5 and Easy (and the attract demos) keep the
// authored cadence.
u8 enemy_curve_windup(u8 id, u8 ticks) BANKED {
    if (id == ENEMY_ORC && enemy_curve_hit_bonus())
        ticks = (u8)(ticks + ORC_LATE_WINDUP);
    return ticks;
}

void enemy_curve_make_alpha(u8 idx) BANKED {
    entity_t *e = &entities[idx];
    e->flags |= EF_ALPHA;
    e->palette = 0x06;
    e->hp = ENEMY_HP_DOUBLE(e->hp);
    e->damage = (u8)(e->damage + 1);
}

u8 enemy_curve_shop_slot(u8 tactical) BANKED {
    if (run_state.bosses_beaten % SHOP_RELIC_EVERY == SHOP_RELIC_EVERY - 1)
        return WARE_ITEM;
    return (tactical == WARE_CHART) ? WARE_SURGE : WARE_CHART;
}

u8 enemy_curve_shop_price(u8 ware) BANKED {
    return (ware == WARE_ITEM) ? PRICE_SHOP_RELIC : pickup_dungeon_ware_price(ware);
}

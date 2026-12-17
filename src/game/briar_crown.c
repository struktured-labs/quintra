#pragma bank 51   // own bank, clear of Harkstone's 49 (#1464), so either PR merges first
// Briar Crown (#1467), the Storm Serpent rebuilt. The serpent files keep the
// body: the trail history, its BG-tile cells, the feed route, the plated
// hedge that blocks shots. This file owns the crown's armour and the fight's
// state. See briar_crown.h and the design doc.
#include <gb/gb.h>
#include "audio/sfx.h"
#include "core/types.h"
#include "game/briar_crown.h"
#include "game/boss_rush.h"
#include "game/enemy_ai.h"
#include "game/entity.h"
#include "game/procgen.h"
#include "game/run_state.h"
#include "game/status.h"
#include "render/tiles.h"
#include "generated/enemies.h"

u8 br_bloom;
static u8 br_ready;
static u8 br_clank_cool;

// The crown is live only in the stage-2 Colossus arena, where the serpent
// body is bound to it (room_world.c). The post-win descent's skin-1 giant
// keeps the old Serpent: its arena never binds the tail.
static u8 is_crown(u8 j) {
    entity_t *e;
    if (!procgen_current_room_is_boss || !serpent_tail_active
        || j != serpent_head_index || j >= MAX_ENTITIES) return 0;
    e = &entities[j];
    return e->type == ENT_ENEMY && (e->flags & EF_ACTIVE)
        && e->ai_data[0] == ENEMY_STONE_SENTINEL && (e->ai_data[3] & 1)
        && e->ai_data[2] == BRIAR_SKIN;
}

void briar_reset(void) BANKED {
    br_ready = 0;
    br_bloom = 0;
    br_clank_cool = 0;
}

static void setup(entity_t *e) {
    br_ready = 1;
    br_bloom = 0;
    // Its volleys and body hit for 1 (the design doc's §5).
    e->damage = BR_HIT;
    // Easy shares the Normal stage share (procgen.c); scale it down here.
    // The max is latched before this tick (enemy_ai.c), so set both.
    if (RUN_IS_EASY() && !rush_active) {
        e->hp = (u8)((u16)e->hp * BR_EASY_HP_PCT / 100u);
        e->ai_data[6] = e->hp;
    }
}

void briar_tick(entity_t *e) BANKED {
    u8 j = (u8)(e - entities);
    if (!is_crown(j)) return;
    if (!br_ready) setup(e);
    if (br_clank_cool) br_clank_cool--;
    // Build step 1: until the buds land, the old unwind (state 2, the
    // slack plates) is the bloom, so the fight stays winnable.
    if (e->state == 2) br_bloom = 2;
    else if (br_bloom) br_bloom--;
    // A shut crown shrugs off any status a hit carried in (spells apply
    // theirs after the pipeline turned the hit away), so no DoT chips it.
    if (!br_bloom) {
        enemy_status_kind[j] = 0;
        enemy_status_ticks[j] = 0;
    }
}

u8 briar_shut(u8 j) BANKED {
    return is_crown(j) && !br_bloom;
}

u8 briar_reject(u8 i, u8 j) BANKED {
    entity_t *s;
    if (!briar_shut(j)) return 0;
    s = &entities[i];
    if (!br_clank_cool) {
        br_clank_cool = 6;
        sfx_play(SFX_TICK);
        fx_spawn(SPR_FX_IMPACT, 0, FIX8_TO_INT(s->x), FIX8_TO_INT(s->y), 5);
    }
    s->flags &= (u8)~(EF_ACTIVE | EF_ALIVE);
    s->type = ENT_NONE;
    return 1;
}

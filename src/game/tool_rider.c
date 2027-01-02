#pragma bank 68   /* pinned: banks 1-63 are full (CLAUDE.md) */
// See tool_rider.h (#2052).
#include <gb/gb.h>

#include "core/rng.h"
#include "core/types.h"
#include "game/entity.h"
#include "game/player.h"
#include "game/projectile.h"
#include "game/rare_enemy.h"
#include "game/status.h"
#include "game/tool_fx.h"
#include "game/tool_rider.h"
#include "content.h"

u8 tool_rider_rolls, tool_rider_procs, tool_rider_last;

static u32 star_hit;    // bit j: this swing's Morningstar has rolled on slot j
static u32 boom_hit;    // bit j: this throw's Boomerang has rolled on slot j
static u8 shadow_turn;  // Corvin's rotation, as his magic turns it

// class_element order (room.c): Wolfkin fire, Sauran lightning, Corvin
// shadow, Picsean ice, Vespine poison. Half the magic's chance each.
static const u8 rider_kind[5] = {
    QSTATUS_BURN, QSTATUS_STOP, QSTATUS_BLIND, QSTATUS_SLOW, QSTATUS_POISON
};
static const u8 rider_chance[5] = { 16, 12, 19, 16, 20 };
static const u8 shadow_kinds[4] = {
    QSTATUS_BLIND, QSTATUS_CONFUSION, QSTATUS_MUTE, QSTATUS_INVERSION
};

static u32 bit_of(u8 j) {
    return (u32)1 << j;
}

static u8 no_rider(const entity_t *e) {
    u8 eid = e->ai_data[0];
    return !(e->flags & EF_ACTIVE) || e->type != ENT_ENEMY
        || ENEMY_IS_COLOSSUS(e)
        || eid == ENEMY_STONE_SENTINEL || eid == ENEMY_STAGE_REAPER
        || e->ai_data[2] == ENEMY_AUX_BELLWARDEN;
}

// One roll for the hero's element: the kind to apply, or QSTATUS_NONE.
static u8 roll(u8 j) {
    u8 c = PLAYER_MAGIC_CLASS, kind;
    if (j >= MAX_ENTITIES || no_rider(&entities[j])) return QSTATUS_NONE;
    if (c >= 5) c = 0;
    ++tool_rider_rolls;
    if (rng_percent() >= rider_chance[c]) return QSTATUS_NONE;
    kind = rider_kind[c];
    if (c == 2) kind = shadow_kinds[(shadow_turn++) & 3];
    else if (c == 4 && rng_range(5) == 0) kind = QSTATUS_CURSE;
    ++tool_rider_procs;
    tool_rider_last = kind;
    return kind;
}

static u8 apply_now(u8 j) {
    u8 kind = roll(j);
    if (kind == QSTATUS_NONE) return 0;
    tool_fx_proc(j, kind, 0);   // #2059: the burst on the hit frame
    status_enemy_apply(j, kind, 0);
    return 1;
}

// After the tool's own Stop on j: queue a rider for when it runs out.
static void queue(u8 j) {
    u8 kind;
    if (enemy_status_kind[j] != QSTATUS_STOP) return;
    kind = roll(j);
    if (kind != QSTATUS_NONE) {
        enemy_status_aux[j] = (u8)(TOOL_RIDER_PENDING | kind);
        tool_fx_proc(j, kind, 1);   // #2059: seen now, lands after the Stop
    }
}

u8 tool_rider_hit(u8 j, u8 i) BANKED {
    entity_t *shot = &entities[i];
    u8 aux = shot->ai_data[6];
    if (j >= MAX_ENTITIES) return 0;
    if (aux == PROJ_AUX_MORNINGSTAR) {
        if (star_hit & bit_of(j)) return 0;
        star_hit |= bit_of(j);
        return apply_now(j);
    }
    if (aux == PROJ_AUX_SPLASH && shot->ai_data[5] == TOOL_BOMB_CENTRE)
        return apply_now(j);
    return 0;
}

void tool_rider_swing(void) BANKED {
    star_hit = 0;
}

void tool_rider_throw(void) BANKED {
    boom_hit = 0;
}

void tool_stun(u8 j, u8 ticks) BANKED {
    status_enemy_apply(j, QSTATUS_STOP, ticks);
    queue(j);
}

// Moved from combat_shot_hit (bank 16 sits at its floor). A stunned enemy
// is not stunned again; one carrying this throw's rider keeps it, so the
// return pass cannot overwrite it with a fresh Stop.
u8 tool_boomerang_hit(u8 j) BANKED {
    entity_t *ej = &entities[j];
    u8 eid = ej->ai_data[0];
    if ((ej->flags & (EF_ELITE | EF_ALPHA | EF_RARE))
        || eid == ENEMY_STONE_SENTINEL || eid == ENEMY_STAGE_REAPER
        || ej->ai_data[2] == ENEMY_AUX_BELLWARDEN
        || enemy_status_kind[j] == QSTATUS_STOP) return 0;
    if ((boom_hit & bit_of(j)) && enemy_status_kind[j] != QSTATUS_NONE)
        return 0;
    status_enemy_apply(j, QSTATUS_STOP, 14);
    if (!(boom_hit & bit_of(j))) {
        boom_hit |= bit_of(j);
        queue(j);
    }
    return 0;
}

void tool_rider_land(u8 j, u8 kind) BANKED {
    status_enemy_apply(j, kind, 0);
}

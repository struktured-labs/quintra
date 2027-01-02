#pragma bank 53   /* pinned: banks 1-31 are full; hydra_huge.c's 43 is filling */
// The Blood Hydra's boss bar v2 pieces (#1584). See hydra_bar.h.
#include <gb/gb.h>

#include "audio/boss_voice.h"
#include "audio/sfx.h"
#include "core/rng.h"
#include "core/types.h"
#include "game/boss_doom.h"
#include "game/boss_doom_harass.h"
#include "game/boss_floor.h"
#include "game/boss_phase.h"
#include "game/boss_rush.h"
#include "game/bullet_kit.h"
#include "game/enemy_ai.h"
#include "game/entity.h"
#include "game/hydra_bar.h"
#include "game/hydra_heads.h"
#include "game/hydra_huge.h"
#include "game/player.h"
#include "game/procgen.h"
#include "game/room.h"
#include "game/run_state.h"
#include "game/spawn_reach.h"
#include "render/tiles.h"
#include "generated/enemies.h"

u8 hb_force;
u8 hb_dooms;
u8 hb_close;
static u8 hb_room = 0xFF;
static u8 hb_act;
static u16 hb_t;                 // frames into the act
static u8 hb_hp0;
static u16 hb_rain_t;
static u8 hb_vent_t;

#define EASY RUN_IS_EASY()
#define DOOM_STATE (SCRATCH_DOOM[0])

// Dry ground the tide leaves: three islands along the south of the arena,
// clear of the coil and in every head's reach (the heads hold in the omen).
// From anywhere on the floor one is at most 13 tiles' walk.
static const u8 isl_x[HB_ISLANDS] = { 4, 12, 20 };

static void clear_adds(void) {
    u8 i;
    entity_t *e = entities;
    for (i = 0; i < MAX_ENTITIES; ++i, ++e)
        if (e->type == ENT_ENEMY && (e->flags & EF_ACTIVE)
            && e->ai_data[0] == ENEMY_BOG_TOAD) {
            fx_spawn(SPR_FX_IMPACT, 4, e->x, e->y, 10);
            entity_kill(i);
        }
}

// Hydralings: the stump of the head that just withered sprouts two.
static void hydralings(u8 head) {
    u8 i, k, alive = 0;
    entity_t *e = entities;
    u8 x = head == 0 ? 11 : head == 2 ? 16 : 13;
    for (i = 0; i < MAX_ENTITIES; ++i, ++e)
        if (e->type == ENT_ENEMY && (e->flags & EF_ACTIVE)
            && e->ai_data[0] == ENEMY_BOG_TOAD) alive++;
    tiles_load_bog_toad_sprite();
    for (k = 0; k < 2 && alive < HB_ADDS; ++k) {
        u8 idx = enemy_spawn(ENEMY_BOG_TOAD, (u8)(x - 1 + k * 2), 7);
        if (idx == 0xFF) return;
        entities[idx].hp = EASY ? 4 : 8;
        fx_spawn(SPR_FX_IMPACT, 4, (i16)((x - 1 + k * 2) << 3), 56, 16);
        alive++;
    }
}

static void fresh(void) {
    boss_doom_reset();
    boss_floor_reset();
    hb_room = run_state.room_counter;
    hb_act = boss_act;
    kit_stream.left = 0;
    hb_t = 0;
    hb_dooms = 0;
    hb_rain_t = hb_vent_t = 0;
}

static void act_change(entity_t *core) {
    u8 i;
    // #1659: the act refill (Normal campaign only), before hb_act moves on.
    if (boss_act > hb_act && !EASY && !rush_active && hb_force != 0xFF
        && run_state.bosses_beaten < BOSSES_TO_WIN) {
        u16 h = (u16)core->hp + HY_PHASE_HP;
        u8 top = core->ai_data[6];
        core->hp = h > top ? top : (u8)h;
    }
    boss_doom_cancel();
    boss_floor_clear_all();
    clear_adds();
    hydra_heads_reset();
    for (i = 0; i < 3; ++i)              // a head cut off in its attack
        if (hh_head(i)[HH_HS] == HH_SPIT) hh_head(i)[HH_HS] = HH_BACK;
    kit_stream.left = 0;
    hb_act = boss_act;
    hb_t = 0;
    hb_dooms = 0;
    // Acts II and III each wither a head (hydra_huge.c): its stump sprouts.
    if (hb_force != 0xFF && (boss_act == 1 || boss_act == 2))
        hydralings(boss_act == 1 ? 0 : 2);
}

static void heads_back(void) {
    u8 i;
    hydra_heads_reset();
    for (i = 0; i < 3; ++i) {
        u8 *h = hh_head(i);
        if (h[HH_HS] != HH_IDLE && h[HH_HS] != HH_DEAD) {
            h[HH_HS] = HH_BACK;
            h[HH_HT] = 0;        // #1659: straight home, no stuck window
        }
    }
}

static void bloodtide(entity_t *core) {
    u8 k;
    boss_floor_clear_all();
    clear_adds();
    heads_back();
    for (k = 0; k < HB_ISLANDS; ++k)
        boss_doom_safe(isl_x[k], HB_ISLAND_Y, HB_ISLAND, HB_ISLAND);
    boss_doom_begin_len(HB_DOOM_OMEN);
    hb_dooms++;
    hb_hp0 = core->hp;
    room_shake(2, 20);
    sfx_play(SFX_ROAR);
    boss_voice(7, BOSS_VOICE_PHASE);
}

// Blood Rain: a marked 3x2 pool on the hero, then red-hot for 72 ticks. #1823:
// it burned 120, and most floor damage was a step onto one already alight.
static void rain(void) {
    u8 hx = (u8)((player.x + 8) >> 3), hy = (u8)((player.y + 12) >> 3);
    u8 tx = hx > 2 ? (u8)(hx - 1) : 1, ty = hy > 1 ? (u8)(hy - 1) : 1;
    if (tx > 24) tx = 24;
    if (ty > 14) ty = 14;
    boss_floor_add(BF_LAVA, tx, ty, 3, 2, 64, 72);
}

static u16 rain_every(void) {
    u16 t = boss_act >= 3 ? HB_RAIN_EVERY - 40 : HB_RAIN_EVERY;
    if (hydra_calm()) return t;
    return hy_fury ? HB_RAIN_FURY : t + HB_RAIN_REST;
}

// A wall vent: spikes out of the side wall nearest the hero, along their row.
static void vent(void) {
    u8 hx = (u8)((player.x + 8) >> 3), hy = (u8)((player.y + 12) >> 3);
    u8 ty = hy > 2 ? (u8)(hy - 2) : 1;
    if (ty > 12) ty = 12;
    boss_floor_add(BF_WALL, hx < 14 ? 1 : 25, ty, 2, 4, 64, 72);
    sfx_play(SFX_TICK);
}

// #1659: the heads whose mouth (x + 4, y + 8) is within 40 px of the hero's
// centre: finale_acts.c's Three Heads skips their lanes (bank 32 is full).
static void mark_close(void) {
    u8 i, m = 0;
    const u8 *h;
    i16 dx, dy;
    for (i = 0; i < 3; ++i) {
        h = hh_head(i);
        dx = (i16)h[HH_HX] + 4 - ((i16)player.x + 8);
        dy = (i16)h[HH_HY] + 8 - ((i16)player.y + 12);
        if (dx > -40 && dx < 40 && dy > -40 && dy < 40) m |= (u8)(1 << i);
    }
    hb_close = m;
}

u8 hydra_bar_tick(entity_t *core) BANKED {
    u8 d;
    mark_close();
    if (!procgen_current_room_is_boss) return 0;
    if (hb_room != run_state.room_counter) fresh();
    if (boss_act != hb_act) act_change(core);
    if (hb_t < 0xFFFF) hb_t++;
    d = DOOM_STATE ? boss_doom_tick() : DOOM_IDLE;
    if (d == DOOM_STRUCK || d == DOOM_SPARED) {
        if (core->x_pad < DOOM_RECOVER_TICKS) core->x_pad = DOOM_RECOVER_TICKS;
    }
    if (DOOM_STATE == DOOM_OMEN) {
        u8 i;
        kit_stream.left = 0;
        for (i = 0; i < MAX_ENTITIES; ++i)
            if (entities[i].type == ENT_PROJECTILE
                && (entities[i].flags & EF_ACTIVE)
                && !(entities[i].flags & EF_PLAYER_PROJ)
                && entities[i].ai_data[5] != DOOM_HARASS_TAG)   // #2083
                entity_kill(i);
        // A tenth of its health torn away in the omen: the tide breaks.
        if (core->hp < hb_hp0 && (u8)(hb_hp0 - core->hp) >= (u8)(core->ai_data[6] / 10u + 1)) {
            boss_doom_cancel();
            room_shake(2, 16);
            sfx_play(SFX_WEAK);
        }
        return 1;
    }
    boss_floor_tick();
    kit_stream_tick((u8)(core->x + 12), (u8)(core->y + 12));
    if (hb_force == 0xFF || !boss_act) return 0;
    if (hb_force == 1
        || (hb_dooms < (boss_act >= 3 ? 2 : 1)
            && hb_t == (hb_dooms ? HB_DOOM_AT2 : HB_DOOM_AT))) {
        hb_force = 0;
        bloodtide(core);
        return 1;
    }
    // #1909: no pool while the hero has a pearl to bat.
    ++hb_rain_t;
    if (!kit_pearls && hb_rain_t >= rain_every()) {
        hb_rain_t = 0;
        rain();
    }
    if ((boss_act >= 3 || (hy_fury && boss_act == 2)) && ++hb_vent_t >= HB_VENT_EVERY) {
        hb_vent_t = 0;
        vent();
    }
    return 0;
}

void hydra_bar_hp(entity_t *core) BANKED {
    if (rush_active || run_state.bosses_beaten >= BOSSES_TO_WIN) return;
    core->hp = HY_HP;
    if (EASY) core->hp = (u8)((u16)HY_HP * HY_EASY_HP_PCT / 100u);
    if (core->ai_data[6]) core->ai_data[6] = core->hp;
}

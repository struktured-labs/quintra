#pragma bank 73   /* beside unnamer_refuse.c; bank 51 is full */
// The Unnamer's boss bar v2 pieces (#1585). See unnamer_bar.h.
#include <gb/gb.h>

#include "audio/boss_voice.h"
#include "audio/sfx.h"
#include "core/rng.h"
#include "core/types.h"
#include "game/boss_doom.h"
#include "game/boss_floor.h"
#include "game/boss_phase.h"
#include "game/boss_rush.h"
#include "game/bullet_kit.h"
#include "game/enemy_ai.h"
#include "game/entity.h"
#include "game/finale_acts.h"
#include "game/player.h"
#include "game/procgen.h"
#include "game/room.h"
#include "game/run_state.h"
#include "game/spawn_reach.h"
#include "game/unnamer_bar.h"
#include "game/unnamer_refuse.h"
#include "game/unnamer_sky.h"
#include "render/tiles.h"
#include "generated/enemies.h"

u8 ub_force;
u8 ub_dooms;
static u8 ub_room = 0xFF;        // the arena this fight was set up in
static u8 ub_act;
static u8 ub_collapses;          // Collapses begun this act
static u8 ub_owns;               // the next blast is the doom's
static u8 ub_hp0;                // HP when the omen began
static u8 ub_star_t, ub_rift_t;

#define EASY RUN_IS_EASY()
#define DOOM_STATE (SCRATCH_DOOM[0])
#define AT_W ((u8)(room_world_width >> 3))
#define AT_H ((u8)(room_world_height >> 3))

static void clear_adds(void) {
    u8 i;
    entity_t *e = entities;
    for (i = 0; i < MAX_ENTITIES; ++i, ++e)
        if (e->type == ENT_ENEMY && (e->flags & EF_ACTIVE)
            && e->ai_data[0] == ENEMY_VOID_HALO) {
            fx_spawn(SPR_FX_IMPACT, 1, e->x, e->y, 10);
            entity_kill(i);
        }
}

// Two Void Halos out of the far corners, away from the hero.
static void halos(void) {
    static const u8 cx[4] = { 3, 24, 3, 24 }, cy[4] = { 3, 3, 13, 13 };
    u8 i, k, alive = 0;
    entity_t *e = entities;
    for (i = 0; i < MAX_ENTITIES; ++i, ++e)
        if (e->type == ENT_ENEMY && (e->flags & EF_ACTIVE)
            && e->ai_data[0] == ENEMY_VOID_HALO) alive++;
    for (k = 0; k < 4 && alive < UB_ADDS; ++k) {
        i16 dx = (i16)(cx[k] << 3) - (i16)player.x, dy = (i16)(cy[k] << 3) - (i16)player.y;
        u8 idx;
        if (dx > -64 && dx < 64 && dy > -64 && dy < 64) continue;
        tiles_load_void_halo_sprite();
        idx = enemy_spawn(ENEMY_VOID_HALO, cx[k], cy[k]);
        if (idx == 0xFF) return;
        entities[idx].hp = EASY ? 4 : 8;
        fx_spawn(SPR_FX_IMPACT, 1, (i16)(cx[k] << 3), (i16)(cy[k] << 3), 16);
        alive++;
    }
}

static void fresh(void) {
    boss_doom_reset();
    boss_floor_reset();
    ub_room = run_state.room_counter;
    ub_act = boss_act;
    kit_stream.left = 0;
    ub_dooms = ub_collapses = ub_owns = 0;
    ub_star_t = ub_rift_t = 0;
    unnamer_refuse_reset();
}

// #1872: the full fight on Normal, and since #1910 Boss Rush's. Easy and the
// descent keep their own.
static u8 full_fight(void) {
    return !EASY && run_state.bosses_beaten < BOSSES_TO_WIN;
}

u8 unnamer_bullet(void) BANKED {
    return full_fight() ? UB_BULLET_FULL : UB_BULLET;
}

static void act_change(entity_t *e) {
    // As the Blood Hydra does (#1659).
    if (boss_act > ub_act && ub_force != 0xFF && full_fight()) {
        u16 h = (u16)e->hp + (rush_active ? UB_PHASE_HP_RUSH
                                 : player.class_id == 1 ? UB_PHASE_HP_SAURAN
                                 : player.class_id == 4 ? UB_PHASE_HP_VESPINE : UB_PHASE_HP);
        u8 top = e->ai_data[6];
        e->hp = h > top ? top : (u8)h;
    }
    boss_doom_cancel();
    boss_floor_clear_all();
    clear_adds();
    ub_act = boss_act;
    ub_dooms = ub_collapses = ub_owns = 0;
    if (ub_force == 0xFF) return;
    // #1910: the Refusal first; Act IV's Halos come when it is over.
    if (unnamer_refuse_begin(e)) return;
    if (boss_act == 1 || boss_act == 3) halos();
}

// Falling Stars: a marked 2x2 on the hero and one more on fair floor.
static void stars(void) {
    u8 hx = (u8)((player.x + 8) >> 3), hy = (u8)((player.y + 12) >> 3), n;
    if (hx < 2) hx = 2;
    if (hy < 2) hy = 2;
    boss_floor_add(BF_COMET, (u8)(hx - 1), (u8)(hy - 1), 2, 2, 44, 90);
    for (n = 0; n < 4; ++n) {
        u8 tx = (u8)(1 + rng_next_u8() % (u8)(AT_W - 3));
        u8 ty = (u8)(1 + rng_next_u8() % (u8)(AT_H - 3));
        if ((u8)(tx - hx + 3) < 6 && (u8)(ty - hy + 3) < 6) continue;
        boss_floor_add(BF_COMET, tx, ty, 2, 2, 52, 90);
        return;
    }
}

// A Void Rift: the floor beside the hero unmakes (3x3), falls away for two
// seconds and comes back.
static void rift(void) {
    u8 hx = (u8)((player.x + 8) >> 3), hy = (u8)((player.y + 12) >> 3);
    u8 tx = hx > 2 ? (u8)(hx - 1) : 1, ty = hy > 2 ? (u8)(hy - 1) : 1;
    if ((u8)(tx + 3) > (u8)(AT_W - 1)) tx = (u8)(AT_W - 4);
    if ((u8)(ty + 3) > (u8)(AT_H - 1)) ty = (u8)(AT_H - 4);
    boss_floor_add(BF_VOID, tx, ty, 3, 3, 56, 120);
}

void unnamer_bar_tick(entity_t *e) BANKED {
    u8 d;
    if (!procgen_current_room_is_boss) return;
    if (ub_room != run_state.room_counter) fresh();
    if (sky_room == SKY_OFF) unnamer_sky_begin();
    if (boss_act != ub_act) act_change(e);
    // The acts give his health back here, not enemy_ai.c's drip (its clock is
    // vy): a point every 3 s was half of what Sauran deals, who never won.
    if (full_fight()) e->vy = 0;
    if (boss_act >= 2) {
        d = unnamer_refuse_tick(e);
        if (d == 1) return;
        if (d == 2 && boss_act == 3) halos();
    }
    d = DOOM_STATE ? boss_doom_tick() : DOOM_IDLE;
    if (d == DOOM_STRUCK || d == DOOM_SPARED) {
        // Spent: it reels, open to the hero's answer.
        if (e->x_pad < DOOM_RECOVER_TICKS) e->x_pad = DOOM_RECOVER_TICKS;
    }
    if (DOOM_STATE == DOOM_OMEN) {
        // The omen is the only thing to read: no other shot lives.
        finale_quiet();
        // A tenth of its health torn away in the omen breaks the Collapse.
        if ((u8)(ub_hp0 - e->hp) >= (u8)(e->ai_data[6] / 10u + 1) && e->hp < ub_hp0) {
            boss_doom_cancel();
            ub_owns = 2;                   // the blast still fires, unaimed
            room_shake(2, 16);
            sfx_play(SFX_WEAK);
        }
        return;
    }
    boss_floor_tick();
    kit_stream_tick((u8)(e->x + 12), (u8)(e->y + 12));
    if (ub_force == 0xFF || !boss_act) return;
    // #1910: the opening after the Refusal is the hero's: no new star or rift
    // until its last second.
    if (e->x_pad > DOOM_RECOVER_TICKS) return;
    if (++ub_star_t >= (boss_act >= 3 ? UB_STARS_EVERY - 40 : UB_STARS_EVERY)) {
        ub_star_t = 0;
        stars();
    }
    if (boss_act >= 2 && ++ub_rift_t >= UB_RIFT_EVERY) {
        ub_rift_t = 0;
        rift();
    }
}

// Acts II and III: the act's first Collapse; Act IV: its first and third.
u8 unnamer_bar_collapse(entity_t *e, u8 k) BANKED {
    u8 tx, ty;
    if (!procgen_current_room_is_boss || ub_force == 0xFF) return 0;
    if (ub_room != run_state.room_counter) fresh();
    ub_collapses++;
    if (ub_force == 1) ub_force = 0;
    else if (!boss_act || ub_dooms >= (boss_act >= 3 ? 2 : 1)
             || (ub_collapses != 1 && ub_collapses != 3)) return 0;
    tx = (k & 1) ? (u8)(AT_W - 1 - UB_CORNER) : 1;
    ty = (k & 2) ? (u8)(AT_H - 1 - UB_CORNER) : 1;
    boss_floor_clear_all();
    clear_adds();
    boss_doom_safe(tx, ty, UB_CORNER, UB_CORNER);
    boss_doom_begin();
    ub_dooms++;
    ub_owns = 1;
    ub_hp0 = e->hp;
    boss_voice(8, BOSS_VOICE_PHASE);
    return 1;
}

u8 unnamer_bar_owns_blast(void) BANKED {
    u8 o = ub_owns;
    ub_owns = 0;
    return o;
}

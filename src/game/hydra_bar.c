#pragma bank 56   /* pinned: banks 1-31 are full; 50-55 are the bar's and its bosses', 57-63 music */
// The Blood Hydra's boss bar v2 (#1584). See hydra_bar.h and
// docs/superpowers/specs/2026-12-20-blood-hydra-overhaul.md
//
// hydra_huge.c owns the coil, the heads and their strikes; this module adds
// what bar v2 asks of every Colossus:
//   head pools  core damage dealt through a head spends its pool; a spent
//               head withers early (never the last one)
//   Bloodtide   the Doom Strike (boss_doom.c): one island; a head withered
//               in the omen opens a second under its stump
//   pools       BF_LAVA under each stump, re-poured while it stands
//   vents       BF_WALL runs along the south wall, Acts III-IV
//   Hydralings  a stump sprouts a Rope (re-tinted red), two an act
#include <gb/gb.h>
#include "audio/boss_voice.h"
#include "audio/sfx.h"
#include "core/types.h"
#include "game/boss_doom.h"
#include "game/boss_floor.h"
#include "game/boss_phase.h"
#include "game/boss_rush.h"
#include "game/enemy_ai.h"
#include "game/entity.h"
#include "game/golem_huge.h"
#include "game/hydra_bar.h"
#include "game/hydra_huge.h"
#include "game/player.h"
#include "game/puzzle_spawner.h"
#include "game/room.h"
#include "game/run_state.h"
#include "render/tiles.h"
#include "generated/enemies.h"

#define EASY RUN_IS_EASY()
#define OBJ_PAL_RED 4

u8 hy_head_hp[3];
u8 hy_doom;
u8 hy_isle;
u8 hy_hit_head = 0xFF;
u8 hy_lings_risen;
u8 hy_close;
u8 hy_depth[3];
u8 hy_act;                    // the act this module last saw (tests pin it)
static u8 hy_doomed;          // a Bloodtide ran this act
static u8 hy_alive;           // living heads, a bit each (stumps = the rest)
static u8 hy_last_hp;         // the core's HP last tick (damage credit)
static u16 hy_act_t;          // ticks into this act
static u16 hy_doom_wait;      // ticks before another Bloodtide may start
static u16 hy_pool_t;         // ticks to the next pour
static u16 hy_vent_t;         // ticks to the next vent
static u16 hy_ling_t;         // ticks to the next Hydraling
static u8 hy_vent_side;

// The islands (tiles; feet rows 2..15, columns 1..26). The coil is x 8..19,
// y 1..5 and the heads rest on rows 6..8, so all three sit south of them.
const u8 hy_isle_x[HY_ISLES] = {  2, 11, 21 };
const u8 hy_isle_y[HY_ISLES] = { 11, 12, 11 };
const u8 hy_isle_w[HY_ISLES] = {  5,  6,  5 };
const u8 hy_isle_h[HY_ISLES] = {  4,  3,  4 };

// Each head's stump (tiles): its root's column (hydra_huge.c root_x 88,
// 108, 128 px) less one, on the rest rows. A Bloodtide answer's second
// island, and the blood pool's place (its top two rows).
static const u8 stump_x[3] = { 10, 12, 15 };
#define STUMP_Y 6
#define STUMP_W 3
#define STUMP_H 3

static u8 stretch(u8 t) {
    u16 v = (u16)t + (t >> 1);
    return v > 255u ? 255u : (u8)v;
}

static u8 living(void) {
    u8 i, m = 0;
    for (i = 0; i < 3; ++i)
        if (hh_head(i)[HH_HS] != HH_DEAD) m |= (u8)(1 << i);
    return m;
}

static u8 count(u8 m) {
    return (u8)((m & 1) + ((m >> 1) & 1) + ((m >> 2) & 1));
}

// The heads whose mouth (x + 4, y + 8) is within 40 px of the hero's centre:
// finale_acts.c's Three Heads skips their lanes (bank 32 has no room).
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
    hy_close = m;
}

// ---------------------------------------------------------------- pools

// Core damage dealt through head i spends its pool; a spent head withers
// unless it is the last. A shot credits the head it touched (hy_hit_head);
// damage with no head (a spell, splash, a Will art: hydra_shut lets those
// through only while a head is open) spends the first open head's pool.
static void spend(u8 i, u8 d) {
    u8 p = hy_head_hp[i];
    if (hh_head(i)[HH_HS] == HH_DEAD) return;
    if (d < p) { hy_head_hp[i] = (u8)(p - d); return; }
    if (count(living()) <= 1) { hy_head_hp[i] = 1; return; }
    hy_head_hp[i] = 0;
    hydra_huge_wither(i);
}

// ------------------------------------------------------------ Hydralings

static void lings_clear(void) {
    u8 i;
    entity_t *e = entities;
    for (i = 0; i < MAX_ENTITIES; ++i, ++e)
        if (e->type == ENT_ENEMY && (e->flags & EF_ACTIVE)
            && e->ai_data[0] == ENEMY_ROPE) {
            fx_spawn(SPR_FX_IMPACT, 5, e->x, e->y, 10);
            entity_kill(i);
        }
}

// A stump sprouts a Hydraling below it, not on the hero.
static void ling_rise(void) {
    u8 i, x, y = (u8)(STUMP_Y + STUMP_H), idx;
    i16 dx, dy;
    u8 stumps = (u8)(~hy_alive & 7);
    if (!stumps || hy_lings_risen >= HY_LINGS) return;
    for (i = 0; i < 3; ++i)
        if (stumps & (1 << i)) break;
    // Alternate stumps when two stand.
    if ((hy_lings_risen & 1) && (stumps & 4) && i != 2) i = 2;
    x = (u8)(stump_x[i] + 1);
    dx = (i16)x * 8 - player.x;
    dy = (i16)y * 8 - player.y;
    if (dx > -32 && dx < 32 && dy > -32 && dy < 32) return;
    idx = enemy_spawn(ENEMY_ROPE, x, y);
    if (idx == 0xFF) return;
    ++hy_lings_risen;
    entities[idx].hp = EASY ? HY_LING_HP / 2 : HY_LING_HP;
    entities[idx].palette = OBJ_PAL_RED;
    // A summoned body: a coin at most, never a heart (#1639's lesson).
    entities[idx].x_frac = PUZZLE_SPAWN_TAG;
    fx_spawn(SPR_SHIELD_AURA, 4, (i16)x * 8, (i16)y * 8, 20);
}

// ----------------------------------------------------------- the floor

static void pour(void) {
    u8 i, stumps = (u8)(~hy_alive & 7);
    for (i = 0; i < 3; ++i)
        if (stumps & (1 << i))
            boss_floor_add(BF_LAVA, stump_x[i], STUMP_Y, STUMP_W, 2,
                           BF_WARN_MIN, EASY ? stretch(HY_POOL_LIVE) : HY_POOL_LIVE);
}

static void vent(void) {
    hy_vent_side ^= 1;
    boss_floor_add(BF_WALL, hy_vent_side ? 15 : 1, 15, 12, 1,
                   BF_WARN_MIN, HY_VENT_LIVE);
}

// ------------------------------------------------------------ Bloodtide

// Feet-to-rectangle walk (px, eight ways): the larger axis gap.
static u8 walk(u8 k) {
    i16 fx = (i16)((player.x + 8) >> 3), fy = (i16)((player.y + 12) >> 3);
    i16 x0 = hy_isle_x[k], y0 = hy_isle_y[k];
    i16 x1 = x0 + hy_isle_w[k] - 1, y1 = y0 + hy_isle_h[k] - 1;
    i16 gx = fx < x0 ? x0 - fx : (fx > x1 ? fx - x1 : 0);
    i16 gy = fy < y0 ? y0 - fy : (fy > y1 ? fy - y1 : 0);
    i16 g = gx > gy ? gx : gy;
    return g > 31 ? 255u : (u8)(g << 3);
}

static void doom_begin(void) {
    u8 k, best = 1, far = 0, w;
    for (k = 0; k < HY_ISLES; ++k) {
        w = walk(k);
        if (w <= HY_ISLE_REACH && w >= far) { far = w; best = k; }
    }
    hy_isle = best;
    lings_clear();
    boss_floor_clear_all();
    boss_doom_reset();
    boss_doom_safe(hy_isle_x[best], hy_isle_y[best], hy_isle_w[best], hy_isle_h[best]);
    boss_doom_begin();
    hy_doom = 1;
    ++hy_doomed;
    boss_voice(HYDRA_SKIN, BOSS_VOICE_PHASE);
}

static void doom_done(void) {
    hy_doom = 0;
    hy_doom_wait = HY_DOOM_GAP;
    hy_pool_t = 60;
    hy_vent_t = HY_VENT_EVERY;
}

// 1 while the omen holds the coil, and through the recover: the heads hang
// limp (no new strike, no volley, no area strike), open to fire.
static u8 doom_tick(void) {
    u8 r = boss_doom_tick();
    if (r == DOOM_OMEN) return 1;
    if (r == DOOM_STRUCK || r == DOOM_SPARED) {
        hy_doom = 2;
        room_shake(3, 20);
        return 1;
    }
    if (r == DOOM_RECOVER) return 1;
    doom_done();
    return 0;
}

// ------------------------------------------------------------------ API

void hydra_bar_spawn(entity_t *core) BANKED {
    u8 i, pool = EASY ? HY_HEAD_HP / 2 : HY_HEAD_HP;
    for (i = 0; i < 3; ++i) hy_head_hp[i] = pool;
    hy_doom = hy_doomed = hy_act = hy_lings_risen = hy_vent_side = 0;
    hy_hit_head = 0xFF;
    hy_alive = 7;
    hy_last_hp = core->hp;
    hy_act_t = hy_doom_wait = 0;
    hy_pool_t = HY_POOL_EVERY;
    hy_vent_t = HY_VENT_EVERY;
    hy_ling_t = HY_LING_EVERY;
    boss_doom_reset();
    boss_floor_reset();
}

void hydra_bar_hp(entity_t *core) BANKED {
    if (!rush_active && run_state.bosses_beaten < BOSSES_TO_WIN) {
        core->hp = HY_HP;
        if (EASY) core->hp = (u8)((u16)HY_HP * HY_EASY_HP_PCT / 100u);
        if (core->ai_data[6]) core->ai_data[6] = core->hp;
    }
    hy_last_hp = core->hp;
}

u8 hydra_bar_tick(entity_t *core) BANKED {
    u8 now, gone, i;
    if (boss_act != hy_act) {
        if (boss_act > hy_act && !EASY && !rush_active) {
            u16 h = (u16)core->hp + HY_PHASE_HP;
            u8 top = core->ai_data[6];
            core->hp = h > top ? top : (u8)h;
        }
        if (hy_doom) {
            boss_doom_cancel_now();
            hy_doom = 0;
        }
        hy_act = boss_act;
        hy_act_t = 0;
        hy_doomed = 0;
        hy_lings_risen = 0;
        boss_floor_clear_all();
    }
    mark_close();
    // Credit the core's damage to the head the shot touched, else to the
    // first open head.
    if (core->hp < hy_last_hp) {
        if (hy_hit_head >= 3) {
            for (i = 0; i < 3; ++i) {
                u8 s = hh_head(i)[HH_HS];
                if (s != HH_IDLE && s != HH_DEAD) { hy_hit_head = i; break; }
            }
        }
        if (hy_hit_head < 3) spend(hy_hit_head, (u8)(hy_last_hp - core->hp));
    }
    hy_hit_head = 0xFF;
    hy_last_hp = core->hp;
    // A head that withered (its pool, or the act's schedule): its stump.
    now = living();
    gone = (u8)(hy_alive & ~now);
    hy_alive = now;
    if (gone && hy_doom == 1) {
        // The answer: the stump is a second island, painted calm now.
        for (i = 0; i < 3; ++i)
            if (gone & (1 << i))
                boss_doom_safe_now(stump_x[i], STUMP_Y, STUMP_W, STUMP_H);
    }
    if (hy_act_t < 0xFFF0u) ++hy_act_t;
    if (hy_doom_wait) --hy_doom_wait;
    if (hy_doom && doom_tick()) return 1;
    if (!hy_doom && hy_act && !hy_doomed && !hy_doom_wait
        && hy_act_t >= HY_DOOM_AFTER && !hydra_huge_heads_busy()) {
        doom_begin();
        return 1;
    }
    boss_floor_tick();
    if (hy_doom) return 0;              // the recover: no new floor or adds
    if (!(~hy_alive & 7)) return 0;     // no stump yet
    if (hy_pool_t) --hy_pool_t;
    else { pour(); hy_pool_t = EASY ? HY_POOL_EVERY_EASY : HY_POOL_EVERY; }
    if (hy_act >= 2) {
        if (hy_vent_t) --hy_vent_t;
        else { vent(); hy_vent_t = HY_VENT_EVERY; }
    }
    if (hy_ling_t) --hy_ling_t;
    else { ling_rise(); hy_ling_t = HY_LING_EVERY; }
    return 0;
}

void hydra_bar_stamp(void) BANKED {
    if (hy_doom == 1) boss_doom_repaint();
    else boss_floor_repaint();
}

void hydra_bar_fall(void) BANKED {
    boss_doom_cancel_now();
    hy_doom = 0;
    boss_floor_clear_all();
    boss_floor_live = 0;
    lings_clear();
}

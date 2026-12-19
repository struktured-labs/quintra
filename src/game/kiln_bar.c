#pragma bank 51   /* pinned: banks 1-31 are full; 52 (kiln.c) nearly so */
// The Kiln King's boss bar v2 pieces (#1580). See kiln_bar.h and
// docs/superpowers/specs/2026-12-19-boss-bar-v2.md.
#include <gb/gb.h>

#include "audio/boss_voice.h"
#include "audio/sfx.h"
#include "core/types.h"
#include "game/boss_doom.h"
#include "game/boss_floor.h"
#include "game/boss_phase.h"
#include "game/cinder_big.h"
#include "game/enemy_ai.h"
#include "game/entity.h"
#include "game/kiln.h"
#include "game/kiln_bar.h"
#include "game/player.h"
#include "game/room.h"
#include "game/run_state.h"
#include "render/hud.h"
#include "render/tiles.h"
#include "generated/enemies.h"

u8 kb_force;
u8 kb_layout;
u8 kb_dooms;
static u8 kb_t;

#define EASY RUN_IS_EASY()

// Three cooled slag islands (3x3 tiles) per layout. Whatever tile the kiln
// stands on (TX 2..18, TY 2..9), one layout keeps all three islands off its
// body; no floor is more than 104 px (13 tiles, walking) from one.
static const u8 isl_tx[KB_LAYOUTS][3] = { { 3, 22, 12 }, { 3, 22, 12 }, { 1, 22, 16 } };
static const u8 isl_ty[KB_LAYOUTS][3] = { { 3, 3, 12 }, { 11, 11, 2 }, { 7, 3, 12 } };

static u8 off_body(u8 tx, u8 ty, u8 w, u8 h) {
    return (u8)(tx + w) <= kiln_tx || tx >= (u8)(kiln_tx + KILN_W)
        || (u8)(ty + h) <= kiln_ty || ty >= (u8)(kiln_ty + KILN_H);
}

static void clear_adds(void) {
    u8 i;
    entity_t *e = entities;
    for (i = 0; i < MAX_ENTITIES; ++i, ++e)
        if (e->type == ENT_ENEMY && (e->flags & EF_ACTIVE)
            && e->ai_data[0] == ENEMY_CINDER_KITE) {
            fx_spawn(SPR_FX_IMPACT, 3, e->x, e->y, 10);
            entity_kill(i);
        }
}

void kiln_bar_start(void) BANKED {
    boss_doom_reset();
    boss_floor_reset();
    kb_dooms = 0;
    kb_t = 0;
    kb_layout = 0xFF;
}

void kiln_bar_act(void) BANKED {
    boss_doom_cancel();
    boss_floor_clear_all();
    clear_adds();
    kb_dooms = 0;
    kb_t = 0;
}

// Acts II and III erupt once, Act IV twice: on the second stoke of the act
// and, in Act IV, the sixth.
u8 kiln_bar_doom_due(u8 beat) BANKED {
    if (boss_act == 0 || kb_force == 0xFF) return 0;   // 0xFF: the older moves' tests
    if (kb_force) { kb_force = 0; return 1; }
    if (kb_dooms >= (boss_act >= 3 ? 2 : 1)) return 0;
    return beat == (u8)(2 + kb_dooms * 4);
}

void kiln_bar_doom_begin(void) BANKED {
    u8 l, k;
    // The omen is the only thing to read: the pools cool, the adds go.
    cinder_fire_clear_all();
    boss_floor_clear_all();
    clear_adds();
    for (l = 0; l < KB_LAYOUTS; ++l) {
        for (k = 0; k < 3; ++k)
            if (!off_body(isl_tx[l][k], isl_ty[l][k], KB_ISLAND, KB_ISLAND)) break;
        if (k == 3) break;
    }
    if (l == KB_LAYOUTS) l = 0;          // unreachable: the islands' proof
    kb_layout = l;
    for (k = 0; k < 3; ++k)
        if (off_body(isl_tx[l][k], isl_ty[l][k], KB_ISLAND, KB_ISLAND))
            boss_doom_safe(isl_tx[l][k], isl_ty[l][k], KB_ISLAND, KB_ISLAND);
    boss_doom_begin_len(KB_DOOM_OMEN);
    kb_dooms++;
    room_shake(1, 12);
    sfx_play(SFX_ROAR);
    boss_voice(2, BOSS_VOICE_PHASE);
}

void kiln_bar_smother(entity_t *e) BANKED {
    u8 cut = (u8)(e->ai_data[6] / 10u);
    boss_doom_cancel();
    if (!cut) cut = 1;
    e->hp = e->hp > cut ? (u8)(e->hp - cut) : 1;
    room_shake(2, 16);
}

// Cinderlings (Act III): a Cinder Kite hops out of a burning pool the hero
// is not standing near, two at most; each relights a pool where it drifts
// when the hero is clear of it.
static void cinderlings(void) {
    u8 i, alive = 0;
    entity_t *e;
    kb_t++;
    for (i = 0, e = entities; i < MAX_ENTITIES; ++i, ++e)
        if (e->type == ENT_ENEMY && (e->flags & EF_ACTIVE)
            && e->ai_data[0] == ENEMY_CINDER_KITE) {
            i16 dx = e->x - player.x, dy = e->y - player.y;
            alive++;
            if ((u8)((kb_t + (i << 3)) % KB_RELIGHT) == 0
                && (dx < -32 || dx > 32 || dy < -32 || dy > 32))
                cinder_fire_add((u8)(e->x + 8), (u8)(e->y + 8),
                                EASY ? 48 : 32, EASY ? 112 : 96, 2);
        }
    if (alive >= KB_ADDS || (kb_t % KB_ADD_EVERY) != 0) return;
    for (i = 0; i < 8; ++i) {
        u8 x, y, idx;
        i16 dx, dy;
        if (!cinder_fire_ttl[i] || cinder_fire_delay[i]) continue;
        x = (u8)((cinder_fire_tx[i] << 3) + (cinder_fire_size[i] << 2));
        y = (u8)((cinder_fire_ty[i] << 3) + (cinder_fire_size[i] << 2));
        dx = (i16)x - (i16)(player.x + 8);
        dy = (i16)y - (i16)(player.y + 12);
        if (dx > -48 && dx < 48 && dy > -48 && dy < 48) continue;
        if (!off_body((u8)((x >> 3) - 1), (u8)((y >> 3) - 1), 2, 2)) continue;
        tiles_load_cinder_kite_sprite();
        idx = enemy_spawn(ENEMY_CINDER_KITE, (u8)(x >> 3), (u8)(y >> 3));
        if (idx == 0xFF) return;
        entities[idx].hp = EASY ? 4 : 8;
        fx_spawn(SPR_FX_IMPACT, 3, (i16)x - 4, (i16)y - 4, 16);
        return;
    }
}

u8 kiln_bar_tick(void) BANKED {
    u8 d = boss_doom_tick();
    boss_floor_tick();
    if (boss_act == 2 && !boss_doom_live() && kb_force != 0xFF) cinderlings();
    return d;
}

// Brick Fall (Act IV): three slabs, each landing 12 frames after the last,
// sweep across the hero's row toward the far side. Step up or down out of
// the two-tile band.
void kiln_bar_brick_fall(void) BANKED {
    u8 hx = (u8)((player.x + 8) >> 3), hy = (u8)((player.y + 12) >> 3);
    u8 k, ty, west = hx >= 14;
    i16 tx;
    if (boss_doom_live() || kb_force == 0xFF) return;
    ty = hy > 1 ? (u8)(hy - 1) : 1;
    if (ty > 14) ty = 14;
    for (k = 0; k < 3; ++k) {
        u8 s = west ? (u8)(2 - k) : k;
        tx = (i16)hx - 7 + (i16)s * KB_BRICK_W;
        if (tx < 1) tx = 1;
        if (tx > 27 - 1 - KB_BRICK_W) tx = 27 - 1 - KB_BRICK_W;
        if (!off_body((u8)tx, ty, KB_BRICK_W, 2)) continue;
        boss_floor_add(BF_COMET, (u8)tx, ty, KB_BRICK_W, 2,
                       (u8)(KB_BRICK_WARN + k * 12), KB_BRICK_LIVE);
    }
    sfx_play(SFX_TICK);
}

void kiln_bar_repaint(void) BANKED {
    boss_floor_repaint();
    boss_doom_repaint();
}

void kiln_bar_off(void) BANKED {
    boss_doom_cancel_now();
    boss_floor_clear_all();
    boss_floor_live = 0;
    clear_adds();
}

void kiln_bar_forget(void) BANKED {
    boss_doom_reset();
    boss_floor_live = 0;
}

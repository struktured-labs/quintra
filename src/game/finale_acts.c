#pragma bank 32

#include <gb/gb.h>

#include "core/rng.h"
#include "core/types.h"
#include "game/boss_phase.h"
#include "game/boss_projectile.h"
#include "game/entity.h"
#include "game/finale_acts.h"
#include "game/hydra_huge.h"
#include "game/hydra_bar.h"
#include "game/player.h"
#include "render/tiles.h"

// Stage 8 Blood Hydra and Stage 9 Void Lord are four-act fights (#318).
// boss_phase.c adds an act at 3/4 health for these two Colossi; acts 1..3
// replace or interleave the base volley with a pattern of their own.
// Spec: docs/superpowers/specs/2026-12-07-finale-acts.md

// tan() band edges for 11.25-degree steps, as minor*64/major.
static u8 aim32(i16 dx, i16 dy) {
    u16 ax = (u16)(dx < 0 ? -dx : dx), ay = (u16)(dy < 0 ? -dy : dy);
    u16 major = ax > ay ? ax : ay, minor = ax > ay ? ay : ax, r;
    u8 k = 4, a;
    if (!major) return 16;
    r = (u16)((minor << 6) / major);
    if (r < 6) k = 0;
    else if (r < 19) k = 1;
    else if (r < 34) k = 2;
    else if (r < 53) k = 3;
    // Angle 0 is up and 8 is right (boss_projectile.c sine table).
    a = ax > ay ? (u8)(8 - k) : k;
    if (dy > 0) a = (u8)(16 - a);
    if (dx < 0) a = (u8)((32 - a) & 31);
    return a;
}

static void shot(i16 x, i16 y, u8 angle, u8 pattern, u8 speed, u8 damage) {
    u8 slot = boss_projectile_spawn(x, y, angle, pattern, 0, damage);
    if (slot != 0xFF) entities[slot].state = speed;
}

// Three Heads: each neck aims its own lane, so the shots converge on the
// hero from three origins instead of stacking on one line.
// #1306: each living head of the huge Hydra spits from its own mouth.
static void hydra_heads(i16 cx, i16 cy, u8 damage) {
    i16 px = (i16)player.x + 8, py = (i16)player.y + 12;
    i16 hx, hy;
    u8 k;
    const u8 *h;
    (void)cx; (void)cy;
    for (k = 0; k < 3; ++k) {
        h = hh_head(k);
        if (h[HH_HS] == HH_DEAD) continue;
        hx = (i16)h[HH_HX] + 4;
        hy = (i16)h[HH_HY] + 8;
        // #1584: no spit point-blank (hydra_bar.c marks the heads within
        // 40 px of the hero, whose lane hit on the frame it spawned).
        if (hy_close & (u8)(1 << k)) continue;
        shot(hx, hy, aim32(px - hx, py - hy), BOSS_SHOT_LANE, 2, damage);
    }
}

// The blood cross: a four-arm cross of curving shots (it was "Bloodtide";
// that is the Doom Strike's name since #1584). The cross turns 45 degrees
// per cast (+ then x), so no straight line stays safe. One Colossus exists
// at a time, so one byte counts the casts.
static u8 tide_turn;
static void hydra_tide(i16 cx, i16 cy, u8 damage) {
    u8 base = (u8)((tide_turn++ & 1) << 2), k;
    for (k = 0; k < 4; ++k)
        shot(cx, cy, (u8)(base + (k << 3)), BOSS_SHOT_ARC, 1, damage);
}

// Rift Lances: the body anchors the weak point is not on fire one aimed
// lance each. Anchors 1 and 3 sit 8 px apart, so 3 fires only while the
// weak point holds 1; two lances never share a line.
static void void_lances(entity_t *e, u8 damage) {
    static const u8 anchor_x[4] = { 40, 104, 160, 104 };
    static const u8 anchor_y[4] = { 32, 32, 64, 40 };
    i16 px = (i16)player.x + 8, py = (i16)player.y + 12;
    u8 k, ax, ay;
    for (k = 0; k < 4; ++k) {
        if (k == (e->state & 3) || (k == 3 && (e->state & 3) != 1)) continue;
        ax = anchor_x[k] + 12; ay = anchor_y[k] + 12;
        fx_spawn(SPR_FX_IMPACT, 2, ax, ay, 10);
        shot(ax, ay, aim32(px - ax, py - ay), BOSS_SHOT_LANE, 2, damage);
    }
}

// Gravity Well: six slow shots appear on a ring around the hero and fall
// inward. Two neighbouring points stay open as the marked way out.
static void void_well(u8 damage) {
    static const i8 ring_x[8] = { 0, 34, 48, 34, 0, -34, -48, -34 };
    static const i8 ring_y[8] = { -48, -34, 0, 34, 48, 34, 0, -34 };
    i16 px = (i16)player.x + 8, py = (i16)player.y + 12;
    u8 gap = rng_range(8), k;
    for (k = 0; k < 8; ++k) {
        if (k == gap || k == ((gap + 1) & 7)) continue;
        shot(px + ring_x[k], py + ring_y[k], (u8)((k << 2) + 16) & 31,
            BOSS_SHOT_LANE, 1, damage);
    }
}

u8 finale_volley(entity_t *e) BANKED {
    u8 damage = e->damage > 3 ? 3 : e->damage;
    i16 cx = FIX8_TO_INT(e->x) + 12;
    i16 cy = FIX8_TO_INT(e->y) + 12;
    u8 state;
    if (!damage) damage = 1;
    if (!boss_act) return 0;

    if (e->ai_data[2] == 7) {
        u8 beat = e->ai_data[5] & 1;
        if (boss_act == 1) {
            // Act II alternates the Act I stack with Three Heads.
            if (beat) return 0;
            hydra_heads(cx, cy, damage);
            e->ai_data[1] = 150;            // #1584: was 40 (a 12 s fight)
        } else if (boss_act == 2) {
            // Act III: heads, tide, then the base volley, whose half-health
            // spiral seeds still belong to this act.
            beat = e->ai_data[5] % 3;
            if (beat == 2) return 0;
            if (beat) hydra_tide(cx, cy, damage);
            else hydra_heads(cx, cy, damage);
            e->ai_data[1] = 140;            // #1584: was 36
        } else {
            // Act IV: every fourth beat is the base quarter-health volley.
            if ((e->ai_data[5] & 3) == 3) return 0;
            hydra_heads(cx, cy, damage);
            hydra_tide(cx, cy, damage);
            e->ai_data[1] = 120;            // #1584: was 34
        }
        e->ai_data[5]++;
        return 1;
    }

    if (e->ai_data[2] != 8) return 0;
    // ai_data[4]: 0 idle, 1 World Collapse charging, 2 lances done,
    // 3 rift done. A blast clears it to 0, so every cycle runs one rift
    // (two in Act IV) before the next Collapse is announced.
    state = e->ai_data[4];
    if (state == 1) return 0;
    if (state == 0) {
        if (boss_act == 2) { void_well(damage); state = 3; }
        else {
            void_lances(e, damage);
            state = boss_act >= 3 ? 2 : 3;
        }
        e->ai_data[1] = boss_act >= 3 ? 48 : 64;
    } else if (state == 2) {
        void_well(damage);
        state = 3;
        e->ai_data[1] = 56;
    } else {
        e->ai_data[4] = 0;
        return 0;
    }
    e->ai_data[4] = state;
    return 1;
}

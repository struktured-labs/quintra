#pragma bank 40

// Max-Will mastery (spec docs/superpowers/specs/2026-11-21-max-will-levels.md).
// Every hero earns cap XP. Corvin's Murderstorm, Picsean's Tide Vortex and
// Vespine's Royal Stinger scale by it (art, charge and recast clocks).
// Tables are indexed [level - 1].

#include <gb/gb.h>

#include "core/types.h"
#include "audio/sfx.h"
#include "game/entity.h"
#include "game/hexa_boss.h"
#include "game/rare_enemy.h"
#include "game/player.h"
#include "game/will.h"
#include "game/will_levels.h"
#include "enemies.h"
#include "render/large_boss.h"

#define CLASS_CORVIN 2
#define CLASS_PICSEAN 3
#define CLASS_VESPINE 4

// §3.8 first-pip spend per level (L4 = 40, the shipped clock).
static const u8 spend_tab[MAXWILL_MAX] = { 16, 24, 32, 40 };
// §3.6 recast lock after a MAX, in frames.
static const u16 recast_tab[MAXWILL_MAX] = { 180, 240, 300, 360 };
// §3.3 intra-tier XP to the next level (L1->L2, L2->L3, L3->L4).
static const u16 xp_need[MAXWILL_MAX - 1] = { 80, 160, 280 };

// §4 Tide Vortex by level. mul is the /256 damage factor (0 = unscaled).
static const u8 vx_rcap[MAXWILL_MAX]  = { 48, 112, 176, 240 };
static const u8 vx_life[MAXWILL_MAX]  = { 24, 44, 64, 84 };
static const u8 vx_grow[MAXWILL_MAX]  = { 18, 36, 54, 72 };
static const u8 vx_mul[MAXWILL_MAX]   = { 77, 136, 197, 0 };
static const u8 vx_heavy[MAXWILL_MAX] = { 2, 3, 5, 6 };
static const u8 vx_cels[MAXWILL_MAX]  = { 4, 6, 8, 12 };
// 72 * 256 / grow, rounded so t == grow lands on the last ease entry.
static const u16 vx_ease[MAXWILL_MAX] = { 1024, 512, 342, 256 };
// Arms kept per 4-arm ring: L1 keeps the whole inner ring, L2 two arms and
// L3 three arms of every ring (until the cel budget runs out).
static const u8 vx_arms[MAXWILL_MAX]  = { 4, 2, 3, 4 };

u8 vortex_life, vortex_grow, vortex_mul;
u16 vortex_ease_step;
static u8 vortex_heavy_cap;
// Latched at the cast so a level gained mid-vortex (its own kills) does
// not reshape the art already on screen.
static u8 vortex_cels, vortex_arms;

static u8 level_index(void) {
    u8 lv = player.maxwill_level;
    if (lv < MAXWILL_MIN) lv = MAXWILL_MIN;
    if (lv > MAXWILL_MAX) lv = MAXWILL_MAX;
    return (u8)(lv - 1);
}

u8 will_levels_art(void) BANKED {
    return (u8)(level_index() + 1);
}

static u8 art_scales(void) {
    return player.class_id == CLASS_CORVIN || player.class_id == CLASS_PICSEAN
        || player.class_id == CLASS_VESPINE;
}

u8 will_levels_clock(void) BANKED {
    // A hero whose art is not levelled yet fires the full art, so it keeps
    // the full art's charge and recast clocks too.
    return art_scales() ? will_levels_art() : MAXWILL_MAX;
}

u16 will_levels_recast_frames(void) BANKED {
    return recast_tab[(u8)(will_levels_clock() - 1)];
}

u8 will_levels_drain(void) BANKED {
    u8 spend = spend_tab[(u8)(will_levels_clock() - 1)];
    while (will_charge_fraction >= spend) {
        will_charge_fraction = (u8)(will_charge_fraction - spend);
        if (++player.will_charge >= WILL_NEXT_MAX) return 1;
    }
    return 0;
}

void will_levels_on_load(void) BANKED {
    player.maxwill_level = (u8)(level_index() + 1);
    if (player.maxwill_level >= MAXWILL_MAX) player.maxwill_xp = 0;
}

static void award(u8 xp) {
    u8 rose = 0;
    if (player.maxwill_level >= MAXWILL_MAX) return;
    player.maxwill_xp = (u16)(player.maxwill_xp + xp);
    while (player.maxwill_level < MAXWILL_MAX
           && player.maxwill_xp >= xp_need[level_index()]) {
        player.maxwill_xp = (u16)(player.maxwill_xp - xp_need[level_index()]);
        player.maxwill_level++;
        rose = 1;
    }
    if (player.maxwill_level >= MAXWILL_MAX) player.maxwill_xp = 0;
    // The cap-up cue is for the hero whose art grows with it.
    if (rose && art_scales()) sfx_play(SFX_WILL);
}

void will_levels_on_kill(u8 j) BANKED {
    const entity_t *e = &entities[j];
    u8 xp = 1;
    if (j == large_boss_index || (hexa_boss_active && j == hexa_core_entity)
        || (e->ai_data[0] == ENEMY_STONE_SENTINEL && (e->ai_data[3] & 1)))
        xp = 8;   // Colossus, large boss, Hexa core
    else if (e->ai_data[0] == ENEMY_STONE_SENTINEL
             || (e->flags & (EF_ELITE | EF_ALPHA | EF_RARE)))
        xp = 2;   // mini-boss, elite, alpha, rare
    award(xp);
}

void will_levels_on_max_cast(void) BANKED {
    award(2);
}

u8 will_levels_vortex(void) BANKED {
    u8 k = level_index();
    vortex_life = vx_life[k];
    vortex_grow = vx_grow[k];
    vortex_mul = vx_mul[k];
    vortex_heavy_cap = vx_heavy[k];
    vortex_ease_step = vx_ease[k];
    vortex_cels = vx_cels[k];
    vortex_arms = vx_arms[k];
    return vx_rcap[k];
}

u8 will_levels_vortex_damage(u8 dmg, u8 heavy) BANKED {
    if (vortex_mul) {
        dmg = (u8)(((u16)dmg * vortex_mul + 128) >> 8);
        if (!dmg) dmg = 1;
    }
    if (heavy && dmg > vortex_heavy_cap) dmg = vortex_heavy_cap;
    return dmg;
}

void will_levels_vortex_trim(u8 *seg) BANKED {
    u8 cels = vortex_cels, arms = vortex_arms;
    u8 s, d = 0, b;
    for (s = 0; s < 12; ++s) {
        if ((u8)(s & 3) >= arms) continue;
        if (d >= cels) break;
        if (d != s) {
            for (b = 0; b < 4; ++b)
                seg[(u8)((d << 2) + b)] = seg[(u8)((s << 2) + b)];
        }
        ++d;
    }
    for (; d < 12; ++d) seg[(u8)(d << 2)] = 0;   // Y = 0 hides the cel
}

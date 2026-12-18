#pragma bank 25

// Random 10-orb (items 10..19) selection with diminishing ATK/SPD/LCK
// weights. One rng_next_u8(), same call count as the old 10+rng_range(10).
// See docs/superpowers/specs/2026-11-17-stat-drop-tune.md.

#include <gb/gb.h>

#include "content.h"
#include "core/rng.h"
#include "core/types.h"
#include "game/pickup.h"
#include "game/player.h"
#include "game/run_state.h"
#include "game/boss_rush.h"

// Taper bands and weights live with the rest of the curve (#1268).
#include "game/stat_curve.h"
#include "render/hud.h"          // HP_CAP

// Tough Skin, Lucky Coin, Mana Gem, Ward Charm. No stacking ATK/SPD, and
// Hunter's Eye stays off this list so LCK cannot cap mid-run from boons
// alone. No Iron Heart (#1276): max HP comes from secrets.
#define BOON_POOL_N 4
static const u8 boon_pool[BOON_POOL_N] = { 13, 14, 15, 16 };

static void stat_raised(u8 *atk_r, u8 *spd_r) {
    u8 id = player.class_id < 5 ? player.class_id : 0;
    u8 base_atk = classes[id].base_stats.atk;
    u8 base_spd = classes[id].base_stats.spd;
    // Wolfkin's +1 SPD perk is part of the starting line, not earned.
    if (id == 0 && base_spd < PLAYER_SPD_MAX) base_spd++;
    if (RUN_IS_EASY()) base_atk = (u8)(base_atk + EASY_ATK_BONUS);
    *atk_r = (player.atk > base_atk) ? (u8)(player.atk - base_atk) : 0;
    *spd_r = (player.spd > base_spd) ? (u8)(player.spd - base_spd) : 0;
}

u8 pickup_map_stat_relic(u8 r) BANKED {
    u8 w[10];
    u8 i, atk_r, spd_r, atk_w, spd_w, lck_w, def_w;
    u16 total, slot, acc;

    stat_raised(&atk_r, &spd_r);
    if (rush_active) {
        /* A Boss Rush keeps its draft as it was before #1268 (weight 1 at
           the high band, ATK high at +5, no DEF or LCK mid band);
           content/src/rush_ref.rs mirrors it draw for draw. */
        atk_w = (atk_r >= 5) ? 1 : (atk_r >= ATK_MID) ? W_MID : W_FULL;
        spd_w = (player.spd >= SPD_ABS_HIGH) ? 1
            : (spd_r >= SPD_EARNED_MID) ? W_MID : W_FULL;
        lck_w = (player.lck >= LCK_HIGH) ? 1 : W_FULL;
        def_w = W_FULL;
    } else {
        atk_w = (atk_r >= ATK_HIGH) ? W_HIGH
            : (atk_r >= ATK_MID) ? W_MID : W_FULL;
        spd_w = (player.spd >= SPD_ABS_HIGH) ? W_HIGH
            : (spd_r >= SPD_EARNED_MID) ? W_MID : W_FULL;
        lck_w = (player.lck >= LCK_HIGH) ? W_HIGH
            : (player.lck >= LCK_MID) ? W_MID : W_FULL;
        def_w = (player.def >= DEF_HIGH) ? W_HIGH
            : (player.def >= DEF_MID) ? W_MID : W_FULL;
    }

    for (i = 0; i < 10; ++i) w[i] = W_FULL;
    /* Iron Heart: in a run, max HP comes from secrets (#1276). A Boss Rush
       keeps its own draft as it was (content/src/rush_ref.rs mirrors it). */
    if (!rush_active) w[0] = 0;
    w[1] = spd_w;              /* Speed Ring */
    w[2] = atk_w;              /* Power Stone */
    w[3] = def_w;              /* Tough Skin */
    w[4] = lck_w;              /* Lucky Coin */
    /* Ward Charm: DEF and LCK. A Boss Rush keeps it at full weight, as
       before #1268 (with LCK 6+ the rush draft had moved off its mirror). */
    w[6] = rush_active ? W_FULL : ((def_w < lck_w) ? def_w : lck_w);
    w[8] = lck_w;              /* Hunter's Eye */
    w[9] = atk_w;              /* Blood Sigil */
    /* Swift Fang grants ATK and SPD; drop it entirely once either line is
       in the high taper so residual random ATK/SPD does not stay at 3/N. */
    w[7] = (atk_w <= W_HIGH || spd_w <= W_HIGH
            || (rush_active && (atk_w <= 1 || spd_w <= 1))) ? 0
        : ((atk_w < spd_w) ? atk_w : spd_w);

    total = 0;
    for (i = 0; i < 10; ++i) total = (u16)(total + w[i]);
    /* Fast path: identical to the historical 10 + (rng_next_u8() % 10).
       Only a Boss Rush reaches it now: a run never weighs the Iron Heart. */
    if (total == 40) return (u8)(10 + (r % 10));

    /* Map 0..255 onto 0..total-1 without an 8-bit software modulo. */
    slot = (u16)(((u16)r * total) >> 8);
    acc = 0;
    for (i = 0; i < 10; ++i) {
        acc = (u16)(acc + w[i]);
        if (slot < acc) return (u8)(10 + i);
    }
    return 10;
}

u8 pickup_roll_stat_relic(void) BANKED {
    return pickup_map_stat_relic(rng_next_u8());
}

// Eighths of headroom left in the relic's emptiest stat: (cap - stat) * 8 /
// cap, 0 for a relic that raises no capped stat. A class relic draw takes
// the pool relic with the most room left (#1268), so Colossus, shop and
// Farfold relics steer to the stat the build lacks instead of capping one.
static u8 room8(u8 stat, u8 cap) {
    return (stat >= cap) ? 0 : (u8)(((u16)(cap - stat) << 3) / cap);
}

u8 pickup_relic_room(u8 item) BANKED {
    u8 best = 0, r;
    switch (item) {
        case 10: return room8(player.hp_max, HP_CAP);        // Iron Heart
        case 11: return room8(player.spd, PLAYER_SPD_MAX);   // Speed Ring
        case 12: case 19: return room8(player.atk, 15);       // ATK relics
        case 13: return room8(player.def, 10);                // Tough Skin
        case 14: case 18: return room8(player.lck, 10);       // LCK relics
        case 15: return room8(player.mp_max, 20);             // Mana Gem
        case 16:                                              // Ward
            best = room8(player.def, 10);
            r = room8(player.lck, 10);
            return (r > best) ? r : best;
        case 17:                                              // Swift Fang
            best = room8(player.atk, 15);
            r = room8(player.spd, PLAYER_SPD_MAX);
            return (r > best) ? r : best;
        default:
            return 0;
    }
}

// A boon relic whose stat is past its mid band is offered as a Mana Gem
// (#1268): elite fights build DEF and LCK early, then stop feeding them, so
// they arrive near cap around stage 8-9 instead of by stage 4.
static u8 boon_tapered(u8 item) {
    u8 id = player.class_id < 5 ? player.class_id : 0;
    u8 base_atk = classes[id].base_stats.atk;
    switch (item) {
        case 12: case 17: case 19:                       // ATK relics
            if (player.atk >= (u8)(base_atk + ATK_MID)) return BOON_TAPER_ITEM;
            break;
        case 13:                                         // Tough Skin
            if (player.def >= DEF_MID) return BOON_TAPER_ITEM;
            break;
        case 14: case 18:                                // LCK relics
            if (player.lck >= BOON_LCK_TAPER) return BOON_TAPER_ITEM;
            break;
        case 16:                                         // Ward: DEF and LCK
            if (player.def >= DEF_MID || player.lck >= LCK_MID)
                return BOON_TAPER_ITEM;
            break;
        default:
            break;
    }
    return item;
}

u8 pickup_boon_relic(u8 roll) BANKED {
    while (roll >= BOON_POOL_N) roll = (u8)(roll - BOON_POOL_N);
    return boon_tapered(boon_pool[roll]);
}


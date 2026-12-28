#pragma bank 50   /* pinned: banks 1-31 are full, and autobank squeezes 7 and 9 */
// Arena tile attacks (#1577). See boss_floor.h and
// docs/superpowers/specs/2026-12-19-boss-bar-v2.md.
#include <gb/gb.h>
#include <gb/cgb.h>

#include "audio/sfx.h"
#include "audio/floor_sfx.h"
#include "core/types.h"
#include "game/boss_doom.h"
#include "game/boss_floor.h"
#include "game/fight_relief.h"
#include "game/player.h"
#include "game/procgen.h"
#include "game/room.h"
#include "game/run_state.h"
#include "game/status.h"
#include "render/hud.h"
#include "render/palette.h"
#include "render/tiles.h"
#include "stages.h"

u8 boss_floor_live;
u8 boss_floor_throb;
// bf_* live in boss_overlay (boss_overlay.h, the FLOOR guest).
static u8 bf_water_t;            // ticks to the next chill in deep water
static u8 bf_safe_x, bf_safe_y;  // the hero's last pose clear of every patch, px

#define EASY RUN_IS_EASY()
#define LIVE  2
#define WARN  1

// ------------------------------------------------------------ drawing

static void vram_poke(u8 bank, u8 x, u8 y, u8 v) {
    volatile u8 *p = (volatile u8 *)(0x9800u
        + ((u16)ROOM_BG_MAP_Y(y) << 5) + ROOM_BG_MAP_X(x));
    __critical {
        VBK_REG = bank;
        while (STAT_REG & 2) ;
        *p = v;
        VBK_REG = 0;
    }
}

// ------------------------------------------------------------ the throb

// Danger throbs (#1737): while any patch is on the floor the crack slot
// flares yellow and dies back to red, every 16 ticks, a hard snap up and a
// fall. The Doom Strike's safe cells breathe instead: slow, cool, no snap.
// Four small patches, so the flare is never a flash of the whole screen.
#define HEAT_LEVELS 4
static const u16 heat[HEAT_LEVELS][4] = {
    { BGR555(16, 4, 0), BGR555(30, 14, 1), BGR555(31, 23, 4), BGR555(31, 31, 18) },
    { BGR555(12, 2, 0), BGR555(24,  8, 0), BGR555(31, 15, 1), BGR555(31, 24,  8) },
    { BGR555( 9, 1, 0), BGR555(19,  4, 0), BGR555(28,  9, 0), BGR555(31, 18,  4) },
    { BGR555( 6, 0, 0), BGR555(15,  2, 0), BGR555(23,  5, 0), BGR555(30, 13,  2) }
};
static u8 bf_heat;               // 0 the room's own colours, else level + 1
static u8 bf_beat;               // ticks of the throb

#define crack_load(c) boss_pal_step(BGPAL_CRACK, (c))   // in VBlank (#1713)

// 1 while the slot wears the room's amber or this module's heat. Another
// owner (Bogheart's flood) keeps what it loaded.
static u8 crack_ours(void) {
    u16 c = palette_bg_shadow[BGPAL_CRACK][2];
    return c == stage_pal_crack[2] || (bf_heat && c == heat[bf_heat - 1][2]);
}

static void heat_tick(void) {
    u8 k = (u8)(bf_beat++ >> 2) & 3;
    // A new level, or a room draw (the Pack) put the amber back.
    if (bf_heat == (u8)(k + 1) && palette_bg_shadow[BGPAL_CRACK][2] == heat[k][2]) return;
    if (!crack_ours()) { bf_heat = 0; return; }
    if (!bf_heat) PALETTE_BG_NOW();      // the first flare is the warning
    bf_heat = (u8)(k + 1);
    crack_load(heat[k]);
}

static void heat_off(void) {
    if (bf_heat && crack_ours()) crack_load(stage_pal_crack);
    bf_heat = 0;
    bf_beat = 0;
}

// The tile and attribute a patch shows at one of its cells.
static void look(u8 i, u8 cx, u8 cy, u8 *t, u8 *a) {
    u8 kind = bf_kind[i], live = bf_painted[i] == LIVE;
    u8 ft, fa;
    room_floor_cell(cx, cy, &ft, &fa);
    fa &= 0xF8;                          // keep bank, flips and priority
    switch (kind) {
    case BF_LAVA:
        *t = live ? BGT_FLOOR : BGT_FLOOR2;
        *a = (u8)(fa | BGPAL_CRACK);
        break;
    case BF_WATER:
        // Deep water churns; its warning is the same hot crack as any other.
        *t = live && !(bf_live[i] & 16) ? BGT_FLOOR : BGT_FLOOR2;
        *a = (u8)(fa | (live ? BGPAL_CRYSTAL : BGPAL_CRACK));
        break;
    case BF_VOID:
        *t = live ? BGT_VOID : BGT_FLOOR2;
        *a = (u8)(fa | BGPAL_CRACK);     // a black hole that glows from below
        break;
    case BF_COMET:
        *t = live ? BGT_RUBBLE : BGT_FLOOR2;
        *a = (u8)(fa | BGPAL_CRACK);
        break;
    default:                            // BF_WALL
        *t = live ? BGT_SPIKES : ft;
        *a = (u8)(fa | BGPAL_CRACK);
        break;
    }
}

static u8 covers(u8 j, u8 x, u8 y) {
    return bf_painted[j]
        && (u8)(x - bf_tx[j]) < bf_w[j] && (u8)(y - bf_ty[j]) < bf_h[j];
}

// A cell under a live patch keeps showing it while a newer patch warns
// over it: the hero must still see the water (or lava) they stand in.
static u8 live_owner(u8 i, u8 x, u8 y) {
    u8 j;
    for (j = 0; j < BF_SLOTS; ++j)
        if (j != i && bf_painted[j] == LIVE && covers(j, x, y)) return j;
    return 0xFF;
}

static void stamp(u8 i) {
    u8 cx, cy, t, a;
    for (cy = 0; cy < bf_h[i]; ++cy)
        for (cx = 0; cx < bf_w[i]; ++cx) {
            u8 x = (u8)(bf_tx[i] + cx), y = (u8)(bf_ty[i] + cy);
            u8 j = bf_painted[i] == LIVE ? 0xFF : live_owner(i, x, y);
            look(j == 0xFF ? i : j, x, y, &t, &a);
            vram_poke(0, x, y, t);
            vram_poke(1, x, y, a);
        }
}

// Floor back under one patch; a cell another patch covers shows that one.
static void unstamp(u8 i) {
    u8 cx, cy, j, t, a;
    if (!bf_painted[i]) return;
    bf_painted[i] = 0;
    for (cy = 0; cy < bf_h[i]; ++cy)
        for (cx = 0; cx < bf_w[i]; ++cx) {
            u8 x = (u8)(bf_tx[i] + cx), y = (u8)(bf_ty[i] + cy);
            for (j = 0; j < BF_SLOTS; ++j)
                if (covers(j, x, y)) break;
            if (j < BF_SLOTS) look(j, x, y, &t, &a);
            else room_floor_cell(x, y, &t, &a);
            vram_poke(0, x, y, t);
            vram_poke(1, x, y, a);
        }
}

// ------------------------------------------------------------ the table

void boss_floor_reset(void) BANKED {
    u8 i;
    for (i = 0; i < BF_SLOTS; ++i)
        bf_kind[i] = bf_warn[i] = bf_live[i] = bf_painted[i] = 0;
    bf_water_t = 0;
    bf_safe_x = bf_safe_y = 0;
    bf_heat = bf_beat = 0;
    boss_floor_live = 1;
    boss_floor_throb = 0;
}

u8 boss_floor_add(u8 kind, u8 tx, u8 ty, u8 w, u8 h, u8 warn, u8 live) BANKED {
    u8 i;
    if (!boss_floor_live || !procgen_current_room_is_boss) return 0xFF;
    for (i = 0; i < BF_SLOTS; ++i)
        if (!bf_kind[i]) break;
    if (i == BF_SLOTS) return 0xFF;
    if (warn < BF_WARN_MIN) warn = BF_WARN_MIN;
    if (EASY) warn = (u8)(warn + (warn >> 1));
    bf_kind[i] = kind;
    bf_tx[i] = tx; bf_ty[i] = ty; bf_w[i] = w; bf_h[i] = h;
    bf_warn[i] = warn;
    bf_live[i] = live;
    bf_painted[i] = WARN;
    stamp(i);
    sfx_floor_wind();
    return i;
}

void boss_floor_clear_all(void) BANKED {
    u8 i;
    if (!boss_floor_live) return;
    for (i = 0; i < BF_SLOTS; ++i) {
        unstamp(i);
        bf_kind[i] = bf_warn[i] = bf_live[i] = 0;
    }
    heat_off();
}

void boss_floor_repaint(void) BANKED {
    u8 i;
    if (!boss_floor_live || !procgen_current_room_is_boss) return;
    for (i = 0; i < BF_SLOTS; ++i)
        if (bf_painted[i]) stamp(i);
}

u8 boss_floor_at(u8 kind, u8 tx, u8 ty) BANKED {
    u8 i;
    if (!boss_floor_live) return 0;
    for (i = 0; i < BF_SLOTS; ++i)
        if (bf_painted[i] == LIVE && (!kind || bf_kind[i] == kind) && covers(i, tx, ty))
            return 1;
    return 0;
}

// 1 if any patch, warning or live, touches column tx in rows ty..ty+h-1
// (#1583: a walking Sun Golem must not step onto one).
u8 boss_floor_in_column(u8 tx, u8 ty, u8 h) BANKED {
    u8 i;
    if (!boss_floor_live) return 0;
    for (i = 0; i < BF_SLOTS; ++i)
        if (bf_kind[i] && (u8)(tx - bf_tx[i]) < bf_w[i]
            && bf_ty[i] < (u8)(ty + h) && (u8)(bf_ty[i] + bf_h[i]) > ty)
            return 1;
    return 0;
}

// ------------------------------------------------------------ the hero

static u8 hurt(u8 damage, u8 iframes) {
    if (player.iframes || player.shield_timer) return 0;
    if (EASY) damage = 1;
    damage = fight_colossus_soak(damage);
    player.hp = player.hp > damage ? (u8)(player.hp - damage) : 0;
    player.iframes = iframes;
    fight_hurt_feedback(damage, SFX_HURT);   // #1645: 0 is a block
    return 1;
}

// Back to the last pose clear of every patch (a void fall, a lava stumble).
// The exact pixels, never the middle of that pose's tile: against a side wall
// the middle is inside the wall, and the hero could not move again (#1825).
// If a body or a wall stands there by now, the hero stays: they walked to
// where they are, so they can walk away.
static void climb_out(void) {
    if (!bf_safe_x || !room_player_position_clear(bf_safe_x, bf_safe_y)) return;
    player.x = (ppos_t)bf_safe_x;
    player.y = (ppos_t)bf_safe_y;
}

u8 boss_floor_tick(void) BANKED {
    u8 i, hit = 0, any = boss_floor_throb, under = 0xFF;
    u8 px, py;
    if (!boss_floor_live || !procgen_current_room_is_boss) return 0;
    px = (u8)((u8)(player.x + 8) >> 3);
    py = (u8)((u8)(player.y + 12) >> 3);
    for (i = 0; i < BF_SLOTS; ++i) {
        if (!bf_kind[i]) continue;
        any = 1;
        if (bf_painted[i] == WARN) {
            if (--bf_warn[i]) {
                // The last eight ticks flash the live look.
                if (bf_warn[i] == 8 || bf_warn[i] == 4) {
                    bf_painted[i] = bf_warn[i] == 8 ? LIVE : WARN;
                    stamp(i);
                    bf_painted[i] = WARN;
                }
                continue;
            }
            bf_painted[i] = LIVE;
            stamp(i);
            sfx_floor_strike();
            if (bf_kind[i] == BF_COMET && covers(i, px, py)) {
                hit |= hurt(2, 50);      // the impact
                room_shake(1, 8);
            }
            continue;
        }
        if (!--bf_live[i]) {
            unstamp(i);
            bf_kind[i] = 0;
            continue;
        }
        if (bf_kind[i] == BF_WATER && !(bf_live[i] & 15)) stamp(i);
        if (covers(i, px, py)) under = i;
    }
    if (!any) {
        if (bf_heat) heat_off();
        return 0;
    }
    heat_tick();
    if (under == 0xFF) {
        bf_safe_x = (u8)player.x;
        bf_safe_y = (u8)player.y;
        bf_water_t = 0;
        return hit;
    }
    switch (bf_kind[under]) {
    case BF_WATER:
        status_player_apply(QSTATUS_SLOW, 30);
        if (!bf_water_t) bf_water_t = 60;
        if (!--bf_water_t) hit |= hurt(1, 30);
        break;
    case BF_COMET:
        hit |= hurt(1, 40);              // the rubble
        break;
    case BF_VOID:
        if (hurt(2, 90)) { hit = 1; climb_out(); }
        break;
    default:                             // lava, wall spikes
        if (hurt(2, 50)) { hit = 1; climb_out(); }
        break;
    }
    return hit;
}

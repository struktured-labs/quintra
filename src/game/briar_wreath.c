#pragma bank 69   /* pinned: briar_crown.c's 51 is shared and filling */
// The Thorn Wreath (#1968). See briar_wreath.h.
#include <gb/gb.h>

#include "game/boss_phase.h"
#include "game/briar_crown.h"
#include "game/briar_snake.h"
#include "game/briar_wreath.h"
#include "game/bullet_kit.h"
#include "game/enemy_ai.h"
#include "game/entity.h"
#include "game/player.h"
#include "game/room.h"
#include "game/run_state.h"
#include "render/tiles.h"
#include "game/briar_wreath_gen.h"

#define EASY RUN_IS_EASY()
#define NONE 0xFFu
#define PAL_GOLD 0x0Du
#define PAL_BONE 0x08u
#define NEAR     56u             // a hero this close walks round her

// Rests between two rounds, by act, and Easy's.
#ifndef WR_PAUSES
#define WR_PAUSES 12, 9, 9, 9    // nine at least: eight looks for a pocket
#endif
static const u8 pause[4] = { WR_PAUSES };
#define PAUSE_EASY 44
#define FIRST 3                  // after she opens

u8 wr_phase, wr_t, wr_gap, wr_clear, wr_count, wr_flew;
static i16 wr_lx, wr_ly;
static u8 wr_fx[WR_SLOTS];
static u8 wr_ang[WR_SLOTS];      // 32 a turn
static u8 wr_n, wr_blades;       // blades are due after this wreath

static const i8 sine[32] = {
    0,3,6,9,11,13,15,16,16,16,15,13,11,9,6,3,
    0,-3,-6,-9,-11,-13,-15,-16,-16,-16,-15,-13,-11,-9,-6,-3
};

static i16 at_x(entity_t *e, u8 a, u8 r) {
    return (i16)e->x + 16 + (i16)(((i16)sine[a & 31u] * r) / 16);
}
static i16 at_y(entity_t *e, u8 a, u8 r) {
    return (i16)e->y + 13 - (i16)(((i16)sine[(u8)(a + 8u) & 31u] * r) / 16);
}

void briar_wreath_load(void) BANKED {
    VBK_REG = 1;
    set_sprite_data(WR_T_PETAL, 6, wr_tiles);
    VBK_REG = 0;
}

// ------------------------------------------------------------ standing

static u8 ours(u8 k) {
    entity_t *f;
    if (wr_fx[k] == NONE) return 0;
    f = &entities[wr_fx[k]];
    return f->type == ENT_FX && (f->flags & EF_ACTIVE) && f->ai_data[5] == WR_TAG;
}

static void stand_place(entity_t *e, u8 k) {
    u8 a = wr_ang[k], out = wr_t > WR_STAND - 4 ? 6 : 0;   // it sprouts
    entity_t *f = &entities[wr_fx[k]];
    f->x = at_x(e, a, (u8)(24 - out)) - 4;
    f->y = at_y(e, a, (u8)(20 - out)) - 4;
    f->state_timer = 3;
}

static void stand_add(entity_t *e, u8 angle, u8 blade) {
    // Needle art by eighth of a turn: tile offset | flips.
    static const u8 face[8] = {
        0, 2, 1, 2 | S_FLIPY, S_FLIPY, 2 | S_FLIPX | S_FLIPY, 1 | S_FLIPX, 2 | S_FLIPX
    };
    i16 x, y;
    u8 i, d;
    if (wr_n >= WR_SLOTS) return;
    angle &= 31u;
    x = at_x(e, angle, 24);
    y = at_y(e, angle, 20);
    // None in the wall: a bullet dies at the border.
    if (x < 13 || y < 13 || x > (i16)room_world_width - 13
        || y > (i16)room_world_height - 13) return;
    i = fx_spawn(WR_T_BLADE, PAL_BONE, x - 4, y - 4, 3);
    if (i == NONE) return;               // no warning, so no bullet either
    // Pale beside the gold thorns, but gold too over the flowering hedge.
    if (boss_act == 2) entities[i].palette = PAL_GOLD;
    if (!blade) {
        d = face[(u8)(angle + 2u) >> 2 & 7u];
        entities[i].sprite_tile = (u8)(WR_T_THORN + (d & 3u));
        entities[i].palette = (u8)(PAL_GOLD | (d & (S_FLIPX | S_FLIPY)));
    }
    entities[i].ai_data[5] = WR_TAG;
    wr_fx[wr_n] = i;
    wr_ang[wr_n] = angle;
    stand_place(e, wr_n++);
}

static void stand_drop(void) {
    u8 k;
    for (k = 0; k < wr_n; ++k) if (ours(k)) entity_kill(wr_fx[k]);
    wr_n = 0;
}

// ------------------------------------------------------------ flying

// Her bullets of this tick (a full clock) get her mark, so they can go out as
// she shuts, and her art: the kit's tile for the style, in her own set.
#define WR_HELD 1           // fresh before the wreath fired: not hers
static void hold_fresh(void) {
    u8 i;
    entity_t *p = entities;
    for (i = MAX_ENTITIES; i; --i, ++p)
        if (p->type == ENT_PROJECTILE && p->ai_data[6] == KIT_MARKER
            && p->state_timer == 240 && !p->ai_data[5])
            p->ai_data[5] = WR_HELD;
}

static void mark_new(void) {
    u8 i;
    entity_t *p = entities;
    for (i = MAX_ENTITIES; i; --i, ++p) {
        if (p->type != ENT_PROJECTILE || p->ai_data[6] != KIT_MARKER) continue;
        if (p->ai_data[5] == WR_HELD) { p->ai_data[5] = 0; continue; }
        if (p->state_timer == 240 && !p->ai_data[5]) {
            p->ai_data[5] = WR_TAG;
            if (p->state == KIT_NEEDLE)
                p->sprite_tile = (u8)(p->sprite_tile - 23u + WR_T_THORN);
            else if (p->state == KIT_STAR) p->sprite_tile = WR_T_PETAL;
            else {
                p->sprite_tile = WR_T_BLADE;
                if (boss_act == 2) p->palette = PAL_GOLD;
            }
        }
    }
}

static void fly(u8 style) {
    u8 k;
    entity_t *f;
    wr_flew = 1;
    kit_damage = BR_HIT;
    // A shard an orb drops this tick is fresh too, and her volley's.
    hold_fresh();
    for (k = 0; k < wr_n; ++k) {
        if (!ours(k)) continue;
        f = &entities[wr_fx[k]];
        kit_shot((u8)(f->x + 4), (u8)(f->y + 4), wr_ang[k], style);
    }
    mark_new();
}

// ------------------------------------------------------------ the pocket

static u8 live_cell(u8 x, u8 y) {
    if (x >= 32 || y >= 17) return 1;
    return serpent_body_live[(u8)((y << 2) + (x >> 3))] & (u8)(1 << (x & 7)) ? 1 : 0;
}

// Act IV's Bramble Creep, by what the screen shows (briar_on_thorn's rule):
// thorn, or the dry twigs that warn of it.
static u8 creep_cell(u8 x, u8 y) {
    volatile u8 *p = (volatile u8 *)(0x9800u
        + ((u16)ROOM_BG_MAP_Y(y) << 5) + ROOM_BG_MAP_X(x));
    u8 t, a;
    __critical {
        VBK_REG = 1;
        while (STAT_REG & 2) ;
        a = *p;
        VBK_REG = 0;
        while (STAT_REG & 2) ;
        t = *p;
    }
    return (a & 0x08) && t >= BR_T_DEAD && t <= BR_T_DEAD + 2;
}

// A hero can stand in pocket g: off the wall, off her live hedge by the pixel
// or two a lash reaches past its cell, and off the bramble.
static u8 spot_clear(entity_t *e, u8 g) {
    u8 a = (u8)((g << 2) + 2u), r, c, c1, r1;
    i16 x = at_x(e, a, 32), y = at_y(e, a, 31);
    if (x < 16 || y < 18 || x > (i16)room_world_width - 16
        || y > (i16)room_world_height - 12) return 0;
    if (!room_player_position_clear(x - 8, y - 12)) return 0;
    c1 = (u8)((u8)(x + 5) >> 3);
    r1 = (u8)((u8)(y + 5) >> 3);
    for (r = (u8)((u8)(y - 5) >> 3); r <= r1; ++r)
        for (c = (u8)((u8)(x - 5) >> 3); c <= c1; ++c)
            if (live_cell(c, r) || (boss_act >= BR_ACT_WITHER && creep_cell(c, r))) return 0;
    return 1;
}

// The cell map is drawn from the trail and can be a few ticks behind it, so the
// place that is chosen asks the trail itself.
static u8 trail_clear(entity_t *e, u8 g) {
    u8 a = (u8)((g << 2) + 2u), k, n = serpent_tail_visible;
    u8 x = (u8)(at_x(e, a, 32) + 10), y = (u8)(at_y(e, a, 31) + 10);
    if (br_wither < n) n = br_wither;
    for (k = 1; k < n; ++k)
        if ((u8)(x - serpent_tail_x[k]) <= 20u && (u8)(y - serpent_tail_y[k]) <= 20u) return 0;
    return 1;
}

static u8 bit(u8 g) { return (u8)(1u << (g & 7u)); }

// Drop the places a close hero cannot walk round to: from the hero's own side,
// both ways, until a blocked one.
static void keep_reachable(entity_t *e) {
    u8 x = (u8)(e->x + 16), y = (u8)(e->y + 13), me, k, got;
    if ((u8)((u8)(player.x + 8) - x + NEAR) >= 2u * NEAR
        || (u8)((u8)(player.y + 12) - y + NEAR) >= 2u * NEAR) return;
    me = (u8)(kit_aim(x, y) >> 2);
    got = wr_clear & bit(me);
    for (k = 1; k < 8 && (wr_clear & bit((u8)(me + k))); ++k) got |= bit((u8)(me + k));
    for (k = 1; k < 8 && (wr_clear & bit((u8)(me - k))); ++k) got |= bit((u8)(me - k));
    wr_clear = got;
}

// The next pocket: the hero's own side first, then a quarter turn on (Act IV
// turns back every third time), or the nearest place that serves.
static u8 pocket(entity_t *e) {
    static const u8 way[8] = { 2, 3, 1, 4, 5, 6, 7, 0 };
    u8 k, g;
    keep_reachable(e);
    if (!wr_clear) return NONE;
    if (!wr_count) wr_gap = (u8)((u8)(kit_aim((u8)(e->x + 16), (u8)(e->y + 13)) >> 2) - 2u);
    for (k = 0; k < 8; ++k) {
        g = way[k];
        if (boss_act >= 3 && wr_count % 3u == 2u) g = (u8)(8u - g);
        g = (u8)((wr_gap + g) & 7u);
        if ((wr_clear & bit(g)) && spot_clear(e, g) && trail_clear(e, g)) return g;
    }
    return NONE;
}

// ------------------------------------------------------------ the round

static void rest_for(u8 t) {
    wr_phase = WR_REST;
    wr_t = t;
}

static void thorns_up(entity_t *e) {
    u8 k, n = EASY ? 3 : 2, g = pocket(e);
    if (g == NONE) { rest_for(9); return; }
    wr_gap = g;
    wr_count++;
    wr_n = 0;
    wr_t = WR_STAND;
    // Easy's third empty place is on the pocket's far side.
    for (k = n; k < 8; ++k) stand_add(e, (u8)((u8)(g + k) << 2), 0);
    wr_phase = WR_THORNS;
    wr_blades = boss_act >= (EASY ? 2 : 1);
    briar_sound(BRS_BUMP);
}

static void blades_up(entity_t *e) {
    u8 a = kit_aim((u8)(e->x + 16), (u8)(e->y + 13));
    wr_n = 0;
    wr_t = WR_STAND;
    stand_add(e, a, 1);
    stand_add(e, (u8)(a + ((wr_count & 1u) ? 4u : 28u)), 1);
    if (boss_act >= 3) stand_add(e, (u8)(a + ((wr_count & 1u) ? 28u : 4u)), 1);
    wr_phase = WR_BLADES;
    wr_blades = 0;
}

void briar_wreath_off(void) BANKED {
    u8 i;
    entity_t *p = entities;
    for (i = 0; i < MAX_ENTITIES; ++i, ++p)
        if ((p->type == ENT_PROJECTILE && p->ai_data[6] == KIT_MARKER
             && p->ai_data[5] == WR_TAG)
            || (p->type == ENT_FX && p->ai_data[5] == WR_TAG
                && (p->flags & EF_ACTIVE))) entity_kill(i);
    wr_phase = WR_OFF;
    wr_n = wr_count = wr_t = 0;
}

void briar_wreath_tick(entity_t *e) BANKED {
    u8 k;
    wr_flew = 0;
    if (!br_bloom) { briar_wreath_off(); return; }
    if (wr_phase == WR_OFF) {
        if (!kit_ready()) return;
        wr_count = 0;
        rest_for(FIRST + 8);
        return;
    }
    // Coiling, lunging or frozen by an act change: nothing stands.
    if (!WR_STATE(e) || e->x_pad) {
        if (wr_phase != WR_REST) stand_drop();
        rest_for(9);
        return;
    }
    if (wr_phase == WR_REST) {
        // The last eight ticks look at one place each.
        if (wr_t <= 8 && wr_t) {
            k = (u8)(wr_t - 1u);
            if (k == 7) wr_clear = 0;
            if (spot_clear(e, k)) wr_clear |= bit(k);
        }
        if (wr_t && --wr_t) return;
        // No warning that could not end in a flight before she shuts.
        if (br_bloom <= WR_STAND) return;
        thorns_up(e);
        return;
    }
    // They move with her, so only when she has moved (or they sprout).
    if (e->x != wr_lx || e->y != wr_ly || wr_t > WR_STAND - 5) {
        wr_lx = e->x;
        wr_ly = e->y;
        for (k = 0; k < wr_n; ++k) if (ours(k)) stand_place(e, k);
    } else
        for (k = 0; k < wr_n; ++k) if (ours(k)) entities[wr_fx[k]].state_timer = 3;
    if (--wr_t) return;
    if (wr_phase == WR_PETALS) fly(KIT_STAR);
    else {
        fly(wr_phase == WR_THORNS ? KIT_NEEDLE : KIT_BLADE);
        briar_sound(BRS_SOFT);
        // Act III: a slow petal down each lane, a tick behind its thorn: all
        // twelve at once cost the game a frame or two.
        if (wr_phase == WR_THORNS && boss_act == 2 && !EASY) {
            wr_phase = WR_PETALS;
            wr_t = 1;
            return;
        }
    }
    stand_drop();
    if (wr_blades && br_bloom > WR_STAND) { blades_up(e); return; }
    rest_for(EASY ? PAUSE_EASY : pause[boss_act & 3u]);
}

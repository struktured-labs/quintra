#pragma bank 60
// Prism Toggle: Oracle / Link's Awakening style crystal-switch chamber.
// Spec: docs/superpowers/specs/2026-11-15-puzzle-variety-and-dungeon-wide-puzzles.md
// (Section 3.2 and the "Batch 1 implementation" addendum).
//
// The chamber templates below are the single source of truth: the Rust
// mirror (tools/crates/quintra-procgen/src/prism_toggle.rs) parses this file
// between the PRISM-TEMPLATES markers and proves every variant solvable with
// base movement + melee, at least two strikes, and softlock-free even when
// shots or bombs flip the orbs from range.
//
// Legend: '#' wall, '.' floor, 'a' amber barrier, 'b' azure barrier,
// 'o' prism orb, 'G' goal seal. The wide court around the chamber is
// cleared to an open ring that touches every doorway. Amber starts raised.

#include <gb/gb.h>
#include <gb/cgb.h>

#include "audio/sfx.h"
#include "core/types.h"
#include "game/entity.h"
#include "game/player.h"
#include "game/prism_toggle.h"
#include "game/puzzle.h"
#include "game/room.h"
#include "game/sun_lattice.h"
#include "render/tiles.h"
#include "render/hud.h"
#include "game/run_state.h"

#define PRISM_TEMPLATE_COUNT 5
#define PRISM_PENDING 4
#define PRISM_STRIKE_COOLDOWN 24

// PRISM-TEMPLATES-BEGIN
static const char prism_templates[PRISM_TEMPLATE_COUNT][PRISM_H][PRISM_W + 1] = {
    /* tier 0 : ring orb, one inner gate */
    {
        "############",
        "a....#.....#",
        "a....#.....#",
        "#....#.....#",
        "#....b..GG.#",
        "o....b..GG.#",
        "#....#.....#",
        "#....#.....#",
        "#....#.....#",
        "#....#.....#",
        "############",
    },
    /* tier 1 : left spine, two chambers on the right */
    {
        "############",
        "a...#......#",
        "a...#...o..#",
        "#...b......#",
        "#...b......#",
        "o...#####aa#",
        "#...#......#",
        "#...#..GG..#",
        "#...#..GG..#",
        "#...#......#",
        "############",
    },
    /* tier 1 : right spine, seal above the lower chamber */
    {
        "############",
        "#......#...#",
        "#..GG..#...#",
        "#..GG..#...#",
        "#......#...#",
        "###aa###...o",
        "#......b...#",
        "#......b...#",
        "#..o...#...a",
        "#......#...a",
        "############",
    },
    /* tier 2 : four chambers, four strikes */
    {
        "############",
        "a....#.....#",
        "a....#..o..#",
        "o....b.....#",
        "#....b.....#",
        "#######aa###",
        "#....#.....#",
        "#.GG.#.....#",
        "#.GG.b..o..#",
        "#....b.....#",
        "############",
    },
    /* tier 2 : four chambers, entrance from below */
    {
        "############",
        "#....b.....#",
        "#.GG.b..o..#",
        "#.GG.#.....#",
        "#....#.....#",
        "#######aa###",
        "#....#.....#",
        "o....b.....#",
        "a....b..o..#",
        "a....#.....#",
        "############",
    },
};
static const u8 prism_template_tier[PRISM_TEMPLATE_COUNT] = { 0, 1, 1, 2, 2 };
// PRISM-TEMPLATES-END

u8 prism_class[PRISM_H][PRISM_W];
u8 prism_raised;
u8 prism_inmate_idx;
u8 prism_inmate_tx, prism_inmate_ty;
u8 prism_seconds;
static u8 prism_subtick, prism_initial, prism_entry_y, prism_entry_x;
static u8 prism_cooldown;
static u8 prism_pending_n;
static u8 prism_pending_x[PRISM_PENDING];
static u8 prism_pending_y[PRISM_PENDING];


static u8 prism_tier(u8 bosses_beaten) {
    if (bosses_beaten == 0) return 0;
    return (bosses_beaten <= 2) ? 1 : 2;
}

// One logical cell occupies four physical tiles. Keep the 132-byte
// class map shared with the lattice, including at both scrolling seams.
static void put_tile(u8 x, u8 y, u8 tile) {
    if (y >= ROOM_H) room_world_bottom[y - ROOM_H][x] = tile;
    else if (x >= ROOM_W) room_world_extension[y][x - ROOM_W] = tile;
    else room_tilemap[y][x] = tile;
}

static void cell(u8 x, u8 y, u8 tile) {
    put_tile(x, y, tile);
    put_tile(x + 1, y, tile);
    put_tile(x, y + 1, tile);
    put_tile(x + 1, y + 1, tile);
}

static void prism_put(u8 x, u8 y, u8 tile, u8 attr) {
    u8 i;
    cell(x, y, tile);
    // Map origins wrap at 32 during slides. Address each quadrant
    // independently and let GBDK wait for safe VRAM access.
    for (i = 0; i < 4; ++i) {
        u8 mx = ROOM_BG_MAP_X(x + (i & 1)), my = ROOM_BG_MAP_Y(y + (i >> 1));
        VBK_REG = 0;
        set_bkg_tiles(mx, my, 1, 1, &tile);
        VBK_REG = 1;
        set_bkg_tiles(mx, my, 1, 1, &attr);
    }
    VBK_REG = 0;
}

// Generous full-sprite box: never raise a barrier into any visible part of
// the champion. The tile stays lowered until the hero has stepped clear.
static u8 prism_under_player(u8 x, u8 y) {
    i16 l = (i16)((i16)x << 3), t = (i16)((i16)y << 3);
    return ((i16)(player.x + 14) > l && (i16)(player.x + 1) < (i16)(l + 16)
        && (i16)(player.y + 16) > t && (i16)player.y < (i16)(t + 16)) ? 1 : 0;
}

static u8 prism_barrier_colour(u8 cls) {
    return (cls == PRISM_CLASS_AMBER) ? 0 : 1;
}


void prism_pen_inmate(void) BANKED {
    entity_t *e;
    if (prism_inmate_idx == 0xFF || !room_puzzle_locked) return;
    e = &entities[prism_inmate_idx];
    if (!(e->flags & EF_ACTIVE) || e->type != ENT_ENEMY) {
        prism_inmate_idx = 0xFF;
        return;
    }
    // Hold the inmate on its off-seal stand for the whole locked visit so
    // it cannot walk onto the gold plate or out a lowered gate mid-puzzle.
    e->x = FIX8((i16)prism_inmate_tx * 8);
    e->y = FIX8((i16)prism_inmate_ty * 8);
    e->vx = e->vy = 0;
}

void prism_prepare(u32 seed, u8 bosses_beaten, u8 solved) BANKED {
    u8 tier = prism_tier(bosses_beaten);
    u8 ids[PRISM_TEMPLATE_COUNT];
    u8 count = 0, i, x, y, pick, mirror, swap;
    for (i = 0; i < PRISM_TEMPLATE_COUNT; ++i)
        if (prism_template_tier[i] == tier) ids[count++] = i;
    pick = ids[(u8)(seed >> 8) % count];
    mirror = (seed & 0x10) ? 1 : 0;
    swap = (seed & 0x20) ? 1 : 0;
    prism_initial = prism_raised = swap;
    prism_seconds = 0;
    prism_cooldown = 0;
    prism_pending_n = 0;
    // Preserve the perimeter and all four doors. A three-tile apron
    // lets a full-size hero circle the chamber and face the outer switch.
    for (y = 1; y < ROOM_WIDE_H_TILES - 1; ++y)
        for (x = 1; x < ROOM_WIDE_W_TILES - 1; ++x)
            put_tile(x, y, BGT_FLOOR);
    for (y = 0; y < PRISM_H; ++y) {
        for (x = 0; x < PRISM_W; ++x) {
            char ch = prism_templates[pick][y][mirror ? (PRISM_W - 1 - x) : x];
            u8 cls = PRISM_CLASS_NONE;
            u8 tile = BGT_FLOOR;
            if (ch == '#') tile = BGT_WALL;
            else if (ch == 'o') { cls = PRISM_CLASS_ORB; tile = BGT_CRYSTAL; }
            // Plain stone + door palette: pebbled FLOOR3 looked like sand.
            else if (ch == 'G') { cls = PRISM_CLASS_GOAL; tile = BGT_FLOOR; }
            else if (ch == 'a' || ch == 'b') {
                u8 colour = (u8)(((ch == 'b') ? 1 : 0) ^ swap);
                cls = colour ? PRISM_CLASS_AZURE : PRISM_CLASS_AMBER;
                tile = (!solved && colour == prism_raised)
                    ? BGT_PILLAR : BGT_FLOOR2;
            }
            prism_class[y][x] = cls;
            cell(PRISM_X0 + 2*x, PRISM_Y0 + 2*y, tile);
            if (ch == 'o' && (!x || x == PRISM_W - 1)) {
                prism_entry_x = x ? PRISM_X0 + 2*PRISM_W : PRISM_X0 - 2;
                prism_entry_y = PRISM_Y0 + 2*y;
            }
        }
    }
    // Ring guards stay in the open apron. One staged inmate occupies the
    // goal pocket; accidental bodies inside other pockets are removed.
    prism_place_flavor_guards();
}

static void prism_paint_barriers(u8 open_all) {
    u8 x, y;
    prism_pending_n = 0;
    for (y = 0; y < PRISM_H; ++y) {
        for (x = 0; x < PRISM_W; ++x) {
            u8 cls = prism_class[y][x];
            u8 tx = (u8)(PRISM_X0 + 2*x), ty = (u8)(PRISM_Y0 + 2*y);
            u8 want;
            if (cls == PRISM_CLASS_ORB) {
                prism_put(tx, ty, BGT_CRYSTAL,
                    prism_raised ? BGPAL_CRYSTAL : BGPAL_CRACK);
                continue;
            }
            if (cls != PRISM_CLASS_AMBER && cls != PRISM_CLASS_AZURE) continue;
            want = (!open_all && prism_barrier_colour(cls) == prism_raised)
                ? BGT_PILLAR : BGT_FLOOR2;
            if (want == BGT_PILLAR && prism_under_player(tx, ty)) {
                if (prism_pending_n < PRISM_PENDING) {
                    prism_pending_x[prism_pending_n] = tx;
                    prism_pending_y[prism_pending_n] = ty;
                    prism_pending_n++;
                }
                want = BGT_FLOOR2;
            }
            if (room_tile_at_px((i16)tx * 8, (i16)ty * 8) != want)
                prism_put(tx, ty, want,
                    (cls == PRISM_CLASS_AMBER) ? BGPAL_CRACK : BGPAL_CRYSTAL);
        }
    }
}

u8 prism_strike(u8 tx, u8 ty) BANKED {
    if (!PRISM_IS_ORB(tx, ty)) return 0;
    if (!room_puzzle_locked || prism_cooldown) return 1;
    prism_cooldown = PRISM_STRIKE_COOLDOWN;
    prism_raised ^= 1;
    prism_seconds = RUN_IS_EASY() ? 12 : run_state.bosses_beaten < 3 ? 9 : 7;
    prism_subtick = 60;
    prism_paint_barriers(0);
    sfx_play_rune(prism_raised ? 4 : 0);
    room_shake(1, 4);
    return 1;
}

void prism_shot_tile(u8 t, u8 tx, u8 ty) BANKED {
    if (t == BGT_PILLAR) sun_lattice_strike(tx, ty);
    else if (t == BGT_CRYSTAL && room_puzzle_kind == PUZZLE_PRISM_TOGGLE)
        prism_strike(tx, ty);
}

u8 prism_tick(void) BANKED {
    u8 i, fx, fy;
    if (prism_cooldown) prism_cooldown--;
    for (i = 0; i < prism_pending_n; ++i) {
        u8 tx = prism_pending_x[i], ty = prism_pending_y[i];
        u8 cls = PRISM_CLASS(tx, ty);
        if (prism_under_player(tx, ty)) continue;
        if (room_puzzle_locked && prism_barrier_colour(cls) == prism_raised)
            prism_put(tx, ty, BGT_PILLAR,
                (cls == PRISM_CLASS_AMBER) ? BGPAL_CRACK : BGPAL_CRYSTAL);
        prism_pending_x[i] = prism_pending_x[prism_pending_n - 1];
        prism_pending_y[i] = prism_pending_y[prism_pending_n - 1];
        prism_pending_n--;
        break;   // one live tile per frame
    }
    if (!room_puzzle_locked) return 0;
    fx = (u8)((player.x + 8) >> 3);
    fy = (u8)((player.y + 12) >> 3);
    if (PRISM_CLASS(fx, fy) != PRISM_CLASS_GOAL) {
        if (!prism_seconds) return 0;
        if (!--prism_subtick) {
            prism_subtick = 60;
            if (!--prism_seconds) {
                // Return to the clear apron before closing a gate. A brief
                // grace period covers a roaming guard near the switch.
                player.x = (i16)prism_entry_x * 8;
                player.y = (i16)prism_entry_y * 8;
                if (player.iframes < 90) player.iframes = 90;
                prism_raised = prism_initial;
                prism_cooldown = PRISM_STRIKE_COOLDOWN;
                prism_paint_barriers(0);
                hud_clear_loot_timer();
                sfx_play_tone_miss();
                return 0;
            }
            if (prism_seconds <= 3) sfx_play(SFX_TICK);
        }
        return 0;
    }
    prism_seconds = 0;
    hud_clear_loot_timer();
    // The seal opens the whole chamber so the way back is never in doubt.
    prism_paint_barriers(1);
    prism_pending_n = 0;
    return 1;
}

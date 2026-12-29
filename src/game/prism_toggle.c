#pragma bank 60
// Prism Toggle: Runes of Virtue / Oracle style switch-and-gate chamber.
// Spec: docs/superpowers/specs/2026-12-24-coupled-switch-chambers.md
//
// Every switch flips its own set of gates and the sets overlap, so a strike
// that opens one way can shut another (#1728). The chambers and their proof
// are described in prism_layout.c.

#include <gb/gb.h>
#include <gb/cgb.h>

#include "audio/sfx.h"
#include "core/types.h"
#include "game/entity.h"
#include "game/player.h"
#include "game/prism_toggle.h"
#include "game/procgen_spawn.h"
#include "game/puzzle.h"
#include "game/room.h"
#include "game/sun_lattice.h"
#include "render/tiles.h"
#include "render/hud.h"
#include "game/run_state.h"

#define PRISM_STRIKE_COOLDOWN 24
// Gate cells plus switches: at most 5 * 2 + 3.
#define PRISM_FIXTURES (PRISM_GATES * 2 + PRISM_SWITCHES)
// Frames a strike's gates pulse; the last PRISM_FIXTURES put every colour back.
#define PRISM_PULSE 64

// prism_class lives in boss_overlay (boss_overlay.h, PRISM).
u8 prism_raised;
u8 prism_flips[PRISM_SWITCHES];
u8 prism_mirror;
u8 prism_inmate_idx;
u8 prism_inmate_tx, prism_inmate_ty;
u8 prism_seconds;
static u8 prism_subtick, prism_initial, prism_entry_y, prism_entry_x;
static u8 prism_cooldown;
// Every gate cell and switch, as y * PRISM_W + x.
static u8 prism_fix[PRISM_FIXTURES];
static u8 prism_fix_n;
// The running pulse: frames left, the switch struck, the fixture it is at.
static u8 prism_pulse, prism_pulse_sw, prism_pulse_at;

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

// Map origins wrap at 32 during slides. Address each quadrant
// independently and let GBDK wait for safe VRAM access.
static void paint_attr(u8 x, u8 y, u8 attr) {
    u8 i;
    VBK_REG = 1;
    for (i = 0; i < 4; ++i)
        set_bkg_tiles(ROOM_BG_MAP_X(x + (i & 1)), ROOM_BG_MAP_Y(y + (i >> 1)),
            1, 1, &attr);
    VBK_REG = 0;
}

static void prism_put(u8 x, u8 y, u8 tile, u8 attr) {
    u8 i;
    cell(x, y, tile);
    VBK_REG = 0;
    for (i = 0; i < 4; ++i)
        set_bkg_tiles(ROOM_BG_MAP_X(x + (i & 1)), ROOM_BG_MAP_Y(y + (i >> 1)),
            1, 1, &tile);
    paint_attr(x, y, attr);
}

// Generous full-sprite box: a gate never rises into any visible part of the
// champion (strike_blocked).
static u8 prism_under_player(u8 x, u8 y) {
    i16 l = (i16)((i16)x << 3), t = (i16)((i16)y << 3);
    return ((i16)(player.x + 14) > l && (i16)(player.x + 1) < (i16)(l + 16)
        && (i16)(player.y + 16) > t && (i16)player.y < (i16)(t + 16)) ? 1 : 0;
}

static u8 gate_up(u8 cls) {
    return (prism_raised >> PRISM_INDEX(cls)) & 1;
}

// Switch colours: red, blue, gold. The seed may trade the first two.
static u8 switch_pal(u8 sw, u8 swap) {
    if (sw == 2) return BGPAL_DOOR;
    return (sw ^ swap) ? BGPAL_CRYSTAL : BGPAL_CRACK;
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
    u8 gate_sw[PRISM_GATES];
    u8 i, x, y, swap, seen = 0;
    // prism_class holds the chamber's letters until the loop below turns
    // each into its class.
    prism_layout_load(seed, bosses_beaten, gate_sw);
    swap = (seed & 0x20) ? 1 : 0;
    prism_initial = prism_raised;
    prism_seconds = 0;
    prism_cooldown = 0;
    prism_fix_n = 0;
    prism_pulse = 0;
    // Preserve the perimeter and all four doors. A three-tile apron
    // lets a full-size hero circle the chamber and face the outer switch.
    for (y = 1; y < ROOM_WIDE_H_TILES - 1; ++y)
        for (x = 1; x < ROOM_WIDE_W_TILES - 1; ++x)
            put_tile(x, y, BGT_FLOOR);
    for (y = 0; y < PRISM_H; ++y) {
        for (x = 0; x < PRISM_W; ++x) {
            char ch = (char)prism_class[y][x];
            u8 cls = PRISM_CLASS_NONE;
            u8 tile = BGT_FLOOR;
            if (ch == '#') tile = BGT_WALL;
            // Plain stone + door palette: pebbled FLOOR3 looked like sand.
            else if (ch == 'G') cls = PRISM_CLASS_GOAL;
            else if (ch >= '1' && ch <= '3') {
                i = (u8)(ch - '1');
                cls = PRISM_CLASS_OF(PRISM_KIND_ORB, i, switch_pal(i, swap));
                tile = BGT_CRYSTAL;
                if (!x || x == PRISM_W - 1) {
                    prism_entry_x = x ? PRISM_X0 + 2*PRISM_W : PRISM_X0 - 2;
                    prism_entry_y = PRISM_Y0 + 2*y;
                }
            } else if (ch >= 'a') {
                u8 g = (u8)(ch - 'a'), bit = (u8)(1 << g);
                u8 sw = gate_sw[g];
                // First post: the gate's lower switch. Second: its higher
                // one, the same switch again when only one moves it.
                i = (sw & 1) ? 0 : (sw & 2) ? 1 : 2;
                if (seen & bit) i = (sw & 4) ? 2 : (sw & 2) ? 1 : 0;
                seen |= bit;
                cls = PRISM_CLASS_OF(PRISM_KIND_GATE, g, switch_pal(i, swap));
                tile = (!solved && (prism_raised & bit)) ? BGT_PILLAR : BGT_FLOOR2;
            }
            prism_class[y][x] = cls;
            if (cls && cls != PRISM_CLASS_GOAL)
                prism_fix[prism_fix_n++] = (u8)(y * PRISM_W + x);
            cell(PRISM_X0 + 2*x, PRISM_Y0 + 2*y, tile);
        }
    }
    // Ring guards stay in the open apron. One staged inmate occupies the
    // goal pocket; accidental bodies inside other pockets are removed.
    prism_place_flavor_guards();
}

// The tile corner of a fixture.
static u8 fix_x(u8 at) { return (u8)(PRISM_X0 + 2 * (at % PRISM_W)); }
static u8 fix_y(u8 at) { return (u8)(PRISM_Y0 + 2 * (at / PRISM_W)); }

// Bring every gate's tiles in line with prism_raised, or lower them all.
static void prism_paint_gates(u8 open_all) {
    u8 n, i;
    u32 caught = 0;
    for (n = 0; n < prism_fix_n; ++n) {
        u8 at = prism_fix[n];
        u8 cls = (&prism_class[0][0])[at];
        u8 tx = fix_x(at), ty = fix_y(at), want;
        if (PRISM_KIND(cls) != PRISM_KIND_GATE) continue;
        want = (!open_all && gate_up(cls)) ? BGT_PILLAR : BGT_FLOOR2;
        if (room_tile_at_px((i16)tx * 8, (i16)ty * 8) == want) continue;
        prism_put(tx, ty, want, PRISM_ATTR_OF(cls));
        // A roaming guard can be standing in the gate as it rises (#1838).
        // Collect overlapping 16px boxes now, then check each actual body
        // after all coupled gates have their final shape.
        if (want == BGT_PILLAR) {
            u8 x = tx * 8, y = ty * 8;
            for (i = 0; i < MAX_ENTITIES; ++i) {
                entity_t *e = &entities[i];
                if (e->type == ENT_ENEMY && (e->flags & EF_ACTIVE)
                    && (u8)(FIX8_TO_INT(e->x) - x + 15) < 31
                    && (u8)(FIX8_TO_INT(e->y) - y + 15) < 31)
                    caught |= (u32)1 << i;
            }
        }
    }
    for (i = 0; caught; ++i, caught >>= 1) {
        if (caught & 1) procgen_settle_spawn(i);
    }
}

// Would this strike raise a gate under the hero? Then it does nothing. A
// gate that waited for the hero to step off let a shooter stand in a gateway,
// strike, and leave by the far side of a gate that should have shut them out:
// 1-2-1 instead of 1-2-3-2-1.
static u8 strike_blocked(u8 set) {
    u8 n;
    set &= (u8)~prism_raised;
    for (n = 0; n < prism_fix_n; ++n) {
        u8 at = prism_fix[n];
        u8 cls = (&prism_class[0][0])[at];
        if (PRISM_KIND(cls) == PRISM_KIND_GATE
            && ((set >> PRISM_INDEX(cls)) & 1)
            && prism_under_player(fix_x(at), fix_y(at))) return 1;
    }
    return 0;
}

u8 prism_strike(u8 tx, u8 ty) BANKED {
    u8 cls = PRISM_CLASS(tx, ty);
    if (PRISM_KIND(cls) != PRISM_KIND_ORB) return 0;
    if (!room_puzzle_locked || prism_cooldown) return 1;
    prism_cooldown = PRISM_STRIKE_COOLDOWN;
    if (strike_blocked(prism_flips[PRISM_INDEX(cls)])) {
        sfx_play(SFX_REFUSE);
        return 1;
    }
    prism_pulse_sw = PRISM_INDEX(cls);
    prism_raised ^= prism_flips[prism_pulse_sw];
    prism_seconds = (u8)((run_state.bosses_beaten < 3
            ? PRISM_SECONDS_EARLY : PRISM_SECONDS_LATE)
        + (RUN_IS_EASY() ? PRISM_SECONDS_EASY : 0));
    prism_subtick = 60;
    prism_paint_gates(0);
    // The switch and the gates it flipped pulse; everything else holds.
    prism_pulse = PRISM_PULSE;
    prism_pulse_at = 0;
    // Each switch has its own pitch.
    sfx_play_rune((u8)(prism_pulse_sw << 1));
    room_shake(1, 4);
    return 1;
}

void prism_shot_tile(u8 t, u8 tx, u8 ty) BANKED {
    if (t == BGT_PILLAR) sun_lattice_strike(tx, ty);
    else if (t == BGT_CRYSTAL && room_puzzle_kind == PUZZLE_PRISM_TOGGLE)
        prism_strike(tx, ty);
}

// One fixture a frame, so the pulse runs round the flipped gates without a
// burst of VRAM writes: bare stone for eight frames, the gate's own colours
// for eight. The last pass leaves every fixture in its own colour.
static void pulse_step(void) {
    u8 tries, at, cls;
    if (!prism_pulse) return;
    prism_pulse--;
    if (prism_pulse < prism_fix_n) {
        at = prism_fix[prism_pulse];
        paint_attr(fix_x(at), fix_y(at), PRISM_ATTR_OF((&prism_class[0][0])[at]));
        return;
    }
    for (tries = 0; tries < prism_fix_n; ++tries) {
        at = prism_fix[prism_pulse_at];
        if (++prism_pulse_at >= prism_fix_n) prism_pulse_at = 0;
        cls = (&prism_class[0][0])[at];
        if (PRISM_KIND(cls) == PRISM_KIND_GATE
            ? !((prism_flips[prism_pulse_sw] >> PRISM_INDEX(cls)) & 1)
            : PRISM_INDEX(cls) != prism_pulse_sw) continue;
        paint_attr(fix_x(at), fix_y(at),
            (prism_pulse & 8) ? (u8)(PRISM_ATTR_OF(cls) & 8) | BGPAL_FLOOR
                : PRISM_ATTR_OF(cls));
        return;
    }
}

u8 prism_tick(void) BANKED {
    u8 fx, fy;
    if (prism_cooldown) prism_cooldown--;
    pulse_step();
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
                prism_paint_gates(0);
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
    prism_paint_gates(1);
    return 1;
}

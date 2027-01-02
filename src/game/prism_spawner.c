#pragma bank 16   // pinned: banks 1-31 are full, 16 has room
// Prism chamber spawn burrows (#1728). An unsolved switch chamber always has
// them, on every stage: one in each room the hero works in (not the goal
// room) and two in the ring's corners. The burrow that sends the next body
// is the nearest one the hero could walk to with the gates as they stand,
// so the pressure is always in the switch pocket or the path the hero is
// on, and a shut pocket never fills up with bodies nobody can reach. Only
// bodies the hero can reach count against the stage's cap, and a room never
// holds more than PRISM_SPAWN_ROOM_CAP. The seal turns every burrow dormant.
//
// It shares puzzle_spawner.c's art, warning, landing rule, clock byte and
// coin-only drops; puzzle_spawner_state holds PRISM_SPAWNER_TAG and one bit
// per burrow. The Rust mirror's proof counts every burrow as a wall.

#include <gb/gb.h>

#include "audio/sfx.h"
#include "core/types.h"
#include "game/enemy_ai.h"
#include "game/entity.h"
#include "game/player.h"
#include "game/prism_toggle.h"
#include "game/puzzle.h"
#include "game/puzzle_spawner.h"
#include "game/room.h"
#include "game/run_state.h"
#include "game/stat_curve.h"
#include "render/tiles.h"

// A switch is four lit studs and the seal inlaid plates on every stage. The
// stages' own crystals would do, but some read as pillars (Verdant Hollow),
// and a lowered gold gate looked like the seal. Both are drawn from VRAM bank
// 1 (PRISM_ATTR_OF) under the ids they already have, crystal and floor, so
// nothing else changes; those slots belong to the Riftwild atlas alone, which
// reloads them on entry.
static const u8 switch_art[16] = {
    0x24, 0x18, 0x5A, 0x3C, 0xB9, 0x7E, 0xB1, 0x7E, 0x81, 0x7E, 0x81, 0x7E, 0x42, 0x3C, 0x3C, 0x00
};
static const u8 seal_art[16] = {
    0x00, 0xFF, 0x7E, 0xFF, 0x7E, 0xC3, 0x66, 0xDB, 0x66, 0xDB, 0x7E, 0xC3, 0x7E, 0xFF, 0x00, 0xFF
};

void prism_art_load(void) BANKED {
    VBK_REG = 1;
    set_bkg_data(BGT_CRYSTAL, 1, switch_art);
    set_bkg_data(BGT_FLOOR, 1, seal_art);
    VBK_REG = 0;
}

#define SPAWN_TELL  10   // 4-frame steps of warning before a body lands
// The search for the hero's zone runs over the steps before the warning, one
// sweep of the chamber a step: all at once it held the game for three frames.
#define SEARCH_STEPS 24
// The zone is full, or no burrow has a clear cell: search again.
#define SPAWN_RETRY  SEARCH_STEPS

// The burrow telling now, 0xFF none.
static u8 burrow;

static u8 burrow_x(u8 i) {
    static const u8 bx[PRISM_BURROWS] = PRISM_BURROW_X;
    // The room burrows turn with the chamber; the ring's stay put.
    return (prism_mirror && i < 4)
        ? (u8)(2 * PRISM_X0 + 2 * PRISM_W - 1 - bx[i]) : bx[i];
}

static u8 burrow_y(u8 i) {
    static const u8 by[PRISM_BURROWS] = PRISM_BURROW_Y;
    return by[i];
}

static u8 stage_index(void) {
    u8 s = run_state.bosses_beaten;
    return (s > 8) ? 8 : s;
}

#define period_steps() puzzle_spawner_period(1, 0)

static u8 zone_cap(void) {
    static const u8 cap[9] = PRISM_SPAWN_CAP;
    u8 c = cap[stage_index()];
    return (RUN_IS_EASY() && c > 1) ? (u8)(c - 1) : c;
}

static u8 tile_at(u8 x, u8 y) {
    return room_tile_at_px((i16)x * 8, (i16)y * 8);
}

// Does any part of a body, a pickup or the hero's own space cover the tile?
static u8 occupied(u8 x, u8 y) {
    u8 i;
    i16 px = (i16)x << 3, py = (i16)y << 3;
    i16 dx = (i16)(player.x + 8) - px, dy = (i16)(player.y + 8) - py;
    if (dx > -40 && dx < 48 && dy > -40 && dy < 48) return 1;
    for (i = 0; i < MAX_ENTITIES; ++i) {
        entity_t *e = &entities[i];
        i16 ex, ey;
        if (!(e->flags & EF_ACTIVE)
            || (e->type != ENT_ENEMY && e->type != ENT_PICKUP)) continue;
        ex = FIX8_TO_INT(e->x);
        ey = FIX8_TO_INT(e->y);
        if (ex < px + 8 && ex + 16 > px && ey < py + 8 && ey + 16 > py) return 1;
    }
    return 0;
}

// The hero's zone on the chamber's 2x2 cells, bit x of zone[y], and whether
// the ring belongs to it. always[] holds the cells that are always open, read
// once on entry; the gates are the only cells that change after that.
static u16 zone[PRISM_H], open[PRISM_H], always[PRISM_H];
static u8 zone_ring;
static u8 gate_n, gate_cx[PRISM_GATES * 2], gate_cy[PRISM_GATES * 2];
static u8 sweep;            // sweeps done for this body, 0 none
static u8 sweep_gates;      // prism_raised when the search began

static void read_cells(void) {
    u8 x, y;
    gate_n = 0;
    for (y = 0; y < PRISM_H; ++y) {
        u16 bits = 0;
        for (x = PRISM_W; x-- > 0;) {
            bits <<= 1;
            if (PRISM_KIND(prism_class[y][x]) == PRISM_KIND_GATE) {
                gate_cx[gate_n] = x;
                gate_cy[gate_n++] = y;
            // A burrow only ever closes the corner cell it stands in.
            } else if (room_tile_walkable(tile_at((u8)(PRISM_X0 + 2 * x),
                    (u8)(PRISM_Y0 + 2 * y)))) bits |= 1;
        }
        always[y] = bits;
    }
}

static void search_begin(void) {
    u8 i, hx = (u8)((player.x + 8) >> 3), hy = (u8)((player.y + 12) >> 3);
    for (i = 0; i < PRISM_H; ++i) {
        open[i] = always[i];
        zone[i] = 0;
    }
    for (i = 0; i < gate_n; ++i) {
        u8 x = gate_cx[i], y = gate_cy[i];
        if (!((prism_raised >> PRISM_INDEX(prism_class[y][x])) & 1))
            open[y] |= (u16)1 << x;
    }
    zone_ring = PRISM_IN(hx, hy) ? 0 : 1;
    if (!zone_ring)
        zone[(u8)(hy - PRISM_Y0) >> 1] = (u16)1 << ((u8)(hx - PRISM_X0) >> 1);
    sweep_gates = prism_raised;
    sweep = 1;
}

// One pass over the rows, down and up in turn. An unfinished search only
// makes the zone smaller than it is, never larger.
static void search_sweep(void) {
    u8 k, y = (sweep & 1) ? 0 : PRISM_H - 1;
    u16 prev = 0;
    for (k = 0; k < PRISM_H; ++k) {
        u8 edge = (y == 0 || y == PRISM_H - 1);
        u16 may = open[y], n = zone[y] | prev;
        // The chamber's border touches the ring.
        if (zone_ring) n |= edge ? 0x0FFFu : 0x0801u;
        n &= may;
        n |= ((n << 1) | (n >> 1)) & may;
        n |= ((n << 1) | (n >> 1)) & may;
        zone[y] = prev = n;
        if (n & (edge ? 0x0FFFu : 0x0801u)) zone_ring = 1;
        if (sweep & 1) y++;
        else y--;
    }
    sweep++;
}

void prism_spawner_prepare(void) BANKED {
    u8 i, mask = 0;
    burrow = 0xFF;
    sweep = 0;
    read_cells();
    for (i = 0; i < PRISM_BURROWS; ++i) {
        u8 x = burrow_x(i), y = burrow_y(i);
        // Skip the goal room: same side of both spines as its inmate.
        if (i < 4 && (u8)(x < 15) == (u8)(prism_inmate_tx < 15)
            && (u8)(y < 15) == (u8)(prism_inmate_ty < 15)) continue;
        if (tile_at(x, y) != BGT_FLOOR || occupied(x, y)) continue;
        if (y >= ROOM_H) room_world_bottom[y - ROOM_H][x] = BGT_SPAWN_LIVE;
        else if (x >= ROOM_W) room_world_extension[y][x - ROOM_W] = BGT_SPAWN_LIVE;
        else room_tilemap[y][x] = BGT_SPAWN_LIVE;
        mask |= (u8)(1 << i);
    }
    if (!mask) return;
    puzzle_spawner_state = (u8)(PRISM_SPAWNER_TAG | mask);
    // The first body comes after a whole period (#2102).
    puzzle_spawner_clock = puzzle_spawner_period(1, 1);
}

static u8 in_zone(u8 tx, u8 ty) {
    if (!PRISM_IN(tx, ty)) return zone_ring;
    return (zone[(u8)(ty - PRISM_Y0) >> 1]
        >> ((u8)(tx - PRISM_X0) >> 1)) & 1 ? 1 : 0;
}

static u8 apart(u8 a, u8 b) { return (u8)(a > b ? a - b : b - a); }

// Is there room in the hero's zone for one more?
static u8 zone_has_room(void) {
    u8 i, n = 0;
    for (i = 0; i < MAX_ENTITIES; ++i) {
        entity_t *e = &entities[i];
        if (!(e->flags & EF_ACTIVE) || e->type != ENT_ENEMY
            || i == prism_inmate_idx || ENEMY_IS_CLEAR_HAZARD(e)) continue;
        if (in_zone((u8)((FIX8_TO_INT(e->x) + 8) >> 3),
                (u8)((FIX8_TO_INT(e->y) + 8) >> 3))) n++;
    }
    return n < zone_cap();
}

// The nearest burrow the hero can walk to that has room to land a body now
// (one beside the hero has none), or 0xFF.
static u8 choose(void) {
    u8 i, best, best_d, hx, hy, left = puzzle_spawner_state;
    hx = (u8)((player.x + 8) >> 3);
    hy = (u8)((player.y + 12) >> 3);
    for (;;) {
        best = best_d = 0xFF;
        for (i = 0; i < PRISM_BURROWS; ++i) {
            u8 x = burrow_x(i), y = burrow_y(i), d;
            if (!(left & (u8)(1 << i))) continue;
            // A room burrow sits in its room's corner; ask for the cell above
            // or below it, which the switch leaves open in every template.
            if (!in_zone(x, (i >= 4) ? y : (y < 15) ? (u8)(y - 2) : (u8)(y + 2)))
                continue;
            d = (u8)(apart(x, hx) + apart(y, hy));
            if (d < best_d) { best_d = d; best = i; }
        }
        if (best == 0xFF || puzzle_spawner_send(burrow_x(best), burrow_y(best), 1))
            return best;
        left &= (u8)~(1 << best);
    }
}

static void tell(void) {
    sfx_play(SFX_TICK);
    (void)fx_spawn(SPR_FX_MUZZLE, 2,
        (i16)burrow_x(burrow) << 3, (i16)burrow_y(burrow) << 3, 12);
}

void prism_spawner_tick(void) BANKED {
    u8 i;
    if (!room_puzzle_locked) {
        // One burrow a frame: each seal waits for a VBlank.
        for (i = 0; i < PRISM_BURROWS; ++i)
            if (puzzle_spawner_state & (u8)(1 << i)) {
                puzzle_spawner_seal(burrow_x(i), burrow_y(i));
                puzzle_spawner_state &= (u8)~(1 << i);
                return;
            }
        puzzle_spawner_state = 0;
        return;
    }
    if ((u8)sys_time & 3) return;      // the clock steps every 4th frame
    // No bodies while the strike clock runs, after a kill, or past the
    // clock byte in a long period (#2102).
    if (puzzle_spawner_resting()) return;
    if (puzzle_spawner_clock) puzzle_spawner_clock--;
    if (puzzle_spawner_clock >= SPAWN_TELL
        && puzzle_spawner_clock <= SPAWN_TELL + SEARCH_STEPS) {
        burrow = 0xFF;
        if (!sweep || sweep_gates != prism_raised) {
            search_begin();
            return;
        }
        if (puzzle_spawner_clock > SPAWN_TELL + 1) {
            search_sweep();
            return;
        }
        if (puzzle_spawner_clock == SPAWN_TELL + 1) {
            if (entity_enemy_count < PRISM_SPAWN_ROOM_CAP
                && !puzzle_spawner_live_full() && zone_has_room())
                return;
        } else {
            burrow = choose();
            if (burrow != 0xFF) {
                tell();
                return;
            }
        }
        sweep = 0;
        puzzle_spawner_clock = SPAWN_TELL + SPAWN_RETRY;
        return;
    }
    if (puzzle_spawner_clock == (SPAWN_TELL >> 1) && burrow != 0xFF) tell();
    if (puzzle_spawner_clock) return;
    sweep = 0;
    puzzle_spawner_clock = (burrow != 0xFF && entity_enemy_count < PRISM_SPAWN_ROOM_CAP
            && puzzle_spawner_send(burrow_x(burrow), burrow_y(burrow), 0))
        ? period_steps() : (u8)(SPAWN_TELL + SPAWN_RETRY);
}

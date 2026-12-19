#pragma bank 45   // own bank: bank 44 filled up with the stage looks and the Hexa sanctum (#1384)
// Room traps (#pit / wall spikes). Pits are 2x2 holes in open floor: walk
// in and the fall is fatal unless a second chance (Phoenix Thread, then
// Last Light, then the Farfold Crown) answers it, exactly as when the
// hearts run out. Wall traps are wall faces that warn in amber, then push
// a 2x2 bed of the ordinary floor spikes out into the room, then pull it
// back. Both are authored after the room's terrain from the run seed and
// the dungeon cell, so a revisit or a Continue rebuilds the same traps
// without touching procgen's RNG stream (the C/Rust parity check).

#include <gb/gb.h>
#include <gb/cgb.h>
#include <string.h>

#include "audio/sfx.h"
#include "core/types.h"
#include "game/boss_rush.h"
#include "game/combat.h"
#include "game/dungeon_director.h"
#include "game/entity.h"
#include "game/law_lock.h"
#include "game/pickup.h"
#include "game/player.h"
#include "game/procgen.h"
#include "game/puzzle.h"
#include "game/room.h"
#include "game/run_state.h"
#include "game/stage_event.h"
#include "game/trap_hazards.h"
#include "game/trap_sentry.h"
#include "game/trap_magma.h"
#include "game/trap_sink.h"
#include "game/trap_drift.h"
#include "render/caster_fx_art.h"   // bas_art_have
#include "game/trap_holes.h"
#include "game/waygear.h"
#include "render/hud.h"
#include "render/tiles.h"

// Idle, warning and out lengths in frames. The warning is longer than a
// dodge-dash and the bed is only two tiles deep, so a hero who sees the
// amber face always has time to step clear.
#define WALL_IDLE_FRAMES 72
#define WALL_WARN_FRAMES 40
#define WALL_OUT_FRAMES  44

#define world_w (TRAP_S->world_w)
#define world_h (TRAP_S->world_h)

static u8 tile_at(u8 x, u8 y) {
    return room_tile_at_px((i16)x << 3, (i16)y << 3);
}

static u8 plain_floor(u8 t);
static u8 law_cell(u8 x, u8 y);

// ---- The placers' floor map (#1438, trap_hazards.h) ------------------------
// A pit's or a sentry's 6x6 ring used to cost 36 tile reads, each a call
// through room_tile_at_px plus plain_floor and law_cell: about 10K cycles a
// candidate site, and a stage-8 court tries hundreds (141 frames on one
// door). The map answers a whole row of a ring at once.

// trap_floor_bits and trap_floor_row_built are reach_queue bytes (#1499).
u8 trap_floor_bits_live;

static const u8 bit8[8] = { 0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80 };
// bits_from[k]: bits k..7 of a map byte (k = 8: none).
static const u8 bits_from[9] = {
    0xFF, 0xFE, 0xFC, 0xF8, 0xF0, 0xE0, 0xC0, 0x80, 0x00
};

static void floor_bit_put(u8 x, u8 y, u8 tile) {
    u8 *b = (TRAP_FLOOR_BITS_ROW(y) + (x >> 3));
    if (plain_floor(tile) && !law_cell(x, y)) *b |= bit8[x & 7];
    else *b &= (u8)~bit8[x & 7];
}

// Tile (x, y) is plain floor off the Law cells. In the room only.
static u8 floor_bit(u8 x, u8 y) {
    if (!trap_floor_row_built[y]) trap_floor_row(y);
    return TRAP_FLOOR_BITS_ROW(y)[x >> 3] & bit8[x & 7];
}

// Every tile of x0..x1, y0..y1 is plain floor off the Law cells. The box
// must lie in the room (x1 < 32, y1 < TRAP_FLOOR_ROWS).
static u8 floor_box_ok(u8 x0, u8 y0, u8 x1, u8 y1) {
    // A byte at a time (#1490): masks for the first and last byte, 0xFF
    // between. The u32 mask and compare cost ~25 frames of a Toxic Mire
    // court's presses, sentries and sweep.
    u8 b0 = (u8)(x0 >> 3), b1 = (u8)(x1 >> 3), b;
    u8 m0 = bits_from[x0 & 7], m1 = (u8)~bits_from[(u8)((x1 & 7) + 1)];
    if (b0 == b1) m0 &= m1;
    for (; y0 <= y1; ++y0) {
        const u8 *row = TRAP_FLOOR_BITS_ROW(y0);
        if (!trap_floor_row_built[y0]) trap_floor_row(y0);
        if ((u8)(row[b0] & m0) != m0) return 0;
        if (b0 == b1) continue;
        for (b = (u8)(b0 + 1); b < b1; ++b)
            if (row[b] != 0xFF) return 0;
        if ((u8)(row[b1] & m1) != m1) return 0;
    }
    return 1;
}

// Read the room as set_raw writes it: the 20x17 core, its 11-column
// extension and the rows below. A row is copied out whole and packed 8
// tiles a byte (2D indexing and two calls a tile cost ~5 frames for a
// 31x31 court), then its Law cells are masked off.
#if BGT_FLOOR3 != BGT_FLOOR2 + 1
#error "floor_bits_build packs FLOOR2 and FLOOR3 as one range"
#endif
#define FB_FLOOR(v) ((v) == BGT_FLOOR || (u8)((v) - BGT_FLOOR2) < 2u)

static u8 fb_byte(const u8 *t) {
    u8 b = 0, v;
    v = t[0]; if (FB_FLOOR(v)) b |= 0x01;
    v = t[1]; if (FB_FLOOR(v)) b |= 0x02;
    v = t[2]; if (FB_FLOOR(v)) b |= 0x04;
    v = t[3]; if (FB_FLOOR(v)) b |= 0x08;
    v = t[4]; if (FB_FLOOR(v)) b |= 0x10;
    v = t[5]; if (FB_FLOOR(v)) b |= 0x20;
    v = t[6]; if (FB_FLOOR(v)) b |= 0x40;
    v = t[7]; if (FB_FLOOR(v)) b |= 0x80;
    return b;
}

// One row, the first time a placer tests it: a placer that tries few
// sites reads few rows. The room's own size, not TRAP_S's copy: the sweep
// (tf_find_sweep) reads rows in rooms trap_prepare_room left early.
void trap_floor_row(u8 y) BANKED {
    u8 ww = (u8)(room_world_width >> 3);
    u8 w = ww > 32 ? 32 : ww;
    u8 row[32];
    u8 *out = TRAP_FLOOR_BITS_ROW(y);
    trap_floor_row_built[y] = 1;
    if (y >= (u8)(room_world_height >> 3)) {
        out[0] = out[1] = out[2] = out[3] = 0;
        return;
    }
    memset(row + w, 0, (u8)(32 - w));
    if (y >= ROOM_H) {
        memcpy(row, room_world_bottom[y - ROOM_H], w);
    } else if (w <= ROOM_W) {
        memcpy(row, room_tilemap[y], w);
    } else {
        memcpy(row, room_tilemap[y], ROOM_W);
        memcpy(row + ROOM_W, room_world_extension[y], (u8)(w - ROOM_W));
    }
    out[0] = fb_byte(row);
    out[1] = fb_byte(row + 8);
    out[2] = fb_byte(row + 16);
    out[3] = fb_byte(row + 24);
    // law_cell: rows 3-7 from column 19, columns 24-28 from row 22.
    if (procgen_current_room_is_large) {
        if (y >= 3 && y <= 7) {
            out[2] &= 0x07;          // columns 16-18 stay
            out[3] = 0;
        } else if (y >= 22)
            out[3] &= 0xE0;          // columns 24-28 go
    }
}

static void floor_bits_build(void) {
    memset(trap_floor_row_built, 0, TRAP_FLOOR_ROWS);
    trap_floor_bits_live = 1;
}

// The floor hazards' sweep (tf_find_sweep, bank 44) reads the map too
// (#1490). Their placers write tiles without keeping it in step, so each
// sweep restarts it: rows rebuild from the tiles as they now stand. It
// stays read-only (trap_floor_bits_live is not set).
void trap_floor_restart(void) BANKED {
    memset(trap_floor_row_built, 0, TRAP_FLOOR_ROWS);
}

u8 trap_floor_box_ok(u8 x0, u8 y0, u8 x1, u8 y1) BANKED {
    return floor_box_ok(x0, y0, x1, y1);
}

static void set_raw(u8 x, u8 y, u8 tile) {
    if (y < ROOM_H) {
        if (x < ROOM_W) room_tilemap[y][x] = tile;
        else room_world_extension[y][x - ROOM_W] = tile;
    } else room_world_bottom[y - ROOM_H][x] = tile;
}

// A placement write: set_raw, and the floor map kept in step for the
// placers after this one (a row not read yet is built from the tiles when
// it is). Runtime repaints (put_live) stay plain set_raw.
static void set_placed(u8 x, u8 y, u8 tile) {
    set_raw(x, y, tile);
    if (trap_floor_bits_live && trap_floor_row_built[y])
        floor_bit_put(x, y, tile);
}

// ---- Strided walks ----------------------------------------------------------
// The placers visit c = (start + k * step) % n for k = 0..n-1 and split c
// into (c % cols, c / cols). Stepping c and its split together gives the
// same sequence without three u16 divisions a candidate (#1438).
static u16 walk_c, walk_n;
static u8 walk_x, walk_y, walk_cols, walk_step;

static void walk_split(void) {
    walk_x = (u8)(walk_c % walk_cols);
    walk_y = (u8)(walk_c / walk_cols);
}

static void walk_begin(u16 start, u16 n, u8 cols, u8 step) {
    walk_c = start;
    walk_n = n;
    walk_cols = cols;
    walk_step = step;
    walk_split();
}

static void walk_next(void) {
    walk_c += walk_step;
    if (walk_c >= walk_n) {
        // Wraps about `step` times a walk: divide then.
        do walk_c -= walk_n; while (walk_c >= walk_n);
        walk_split();
        return;
    }
    walk_x += walk_step;
    while (walk_x >= walk_cols) {
        walk_x -= walk_cols;
        ++walk_y;
    }
}

// The caller has waited for VBlank once for the whole batch.
static void put_live(u8 x, u8 y, u8 tile, u8 attr) {
    set_raw(x, y, tile);
    VBK_REG = 0;
    set_bkg_tiles(ROOM_BG_MAP_X(x), ROOM_BG_MAP_Y(y), 1, 1, &tile);
    VBK_REG = 1;
    set_bkg_tiles(ROOM_BG_MAP_X(x), ROOM_BG_MAP_Y(y), 1, 1, &attr);
    VBK_REG = 0;
}

static u8 plain_floor(u8 t) {
    return t == BGT_FLOOR || t == BGT_FLOOR2 || t == BGT_FLOOR3;
}

u8 trap_pend_live;   // trap_hazards.h

static u8 trap_hash(u8 salt) {
    u16 h = (u16)run_state.run_seed ^ (u16)(run_state.run_seed >> 16);
    h ^= (u16)((u16)run_state.bosses_beaten << 11);
    h ^= (u16)((u16)run_state_dungeon_local() * 0x9E37u);
    h ^= (u16)((u16)salt << 5);
    h ^= (u16)(h << 7);
    h ^= (u16)(h >> 9);
    h ^= (u16)(h << 8);
    return (u8)(h ^ (h >> 8));
}

// Any doorway in the box (x0..x1, y0..y1), clipped to the room: an open
// door, or a closed Law Lock gate (a pillar pair on the room's edge).
static u8 door_near(i8 x0, i8 y0, i8 x1, i8 y1) {
    i8 x, y;
    if (x0 < 0) x0 = 0;
    if (y0 < 0) y0 = 0;
    if (x1 >= (i8)world_w) x1 = (i8)(world_w - 1);
    if (y1 >= (i8)world_h) y1 = (i8)(world_h - 1);
    for (y = y0; y <= y1; ++y)
        for (x = x0; x <= x1; ++x) {
            u8 t = tile_at((u8)x, (u8)y);
            if (t == BGT_DOOR) return 1;
            if (t == BGT_PILLAR && (x == 0 || y == 0
                || x == (i8)(world_w - 1) || y == (i8)(world_h - 1))) return 1;
        }
    return 0;
}

// Any active body (enemy, pickup, fixture) whose 16x16 box touches tiles
// x0..x1, y0..y1.
static u8 body_near(u8 x0, u8 y0, u8 x1, u8 y1) {
    u8 i;
    i16 l = (i16)x0 << 3, t = (i16)y0 << 3;
    i16 r = ((i16)x1 << 3) + 8, b = ((i16)y1 << 3) + 8;
    for (i = 0; i < MAX_ENTITIES; ++i) {
        i16 ex, ey;
        if (!(entities[i].flags & EF_ACTIVE)) continue;
        if (entities[i].type == ENT_PROJECTILE || entities[i].type == ENT_FX)
            continue;
        ex = FIX8_TO_INT(entities[i].x);
        ey = FIX8_TO_INT(entities[i].y);
        if (ex + 16 > l && ex < r && ey + 16 > t && ey < b) return 1;
    }
    return 0;
}

static u8 near_hero(u8 cx, u8 cy, u8 dist) {
    u8 hx = (u8)((player.x + 8) >> 3);
    u8 hy = (u8)((player.y + 12) >> 3);
    u8 dx = hx > cx ? (u8)(hx - cx) : (u8)(cx - hx);
    u8 dy = hy > cy ? (u8)(hy - cy) : (u8)(cy - hy);
    return (u8)(dx + dy) < dist;
}

// Ambient Law architecture rewrites these cells when its altar turns.
static u8 law_cell(u8 x, u8 y) {
    if (!procgen_current_room_is_large) return 0;
    return (y >= 3 && y <= 7 && x >= 19)
        || (x >= 24 && x <= 28 && y >= 22);
}

// ---- Pits ----------------------------------------------------------------

// A pit at (x,y)..(x+1,y+1) needs a 6x6 window of plain floor around it,
// so a two-tile lane (the hero's width) always runs round the hole and it
// can never cut a route. It keeps four tiles from every door, five from
// where the hero arrives, and off the door-to-door cross.
static u8 pit_site_ok(u8 x, u8 y) {
    if (x < 3 || y < 3 || (u8)(x + 5) > world_w || (u8)(y + 5) > world_h)
        return 0;
    // Never on the straight lanes between the core's opposite doorways
    // (columns 9-10, rows 8-9), which wide rooms also use as their seams.
    if (x == 8 || x == 10 || y == 8) return 0;
    if (!floor_box_ok((u8)(x - 2), (u8)(y - 2), (u8)(x + 3), (u8)(y + 3)))
        return 0;
    if (near_hero((u8)(x + 1), (u8)(y + 1), 6)) return 0;
    if (body_near((u8)(x - 1), (u8)(y - 1), (u8)(x + 2), (u8)(y + 2)))
        return 0;
    return !door_near((i8)(x - 4), (i8)(y - 4), (i8)(x + 5), (i8)(y + 5));
}

static void place_pits(u8 want, u8 seed) {
    u8 cols = (u8)((world_w - 6) >> 1); // even x from 4
    u8 rows = (u8)((world_h - 6) >> 1); // even y from 4
    u16 n, k, start;
    u8 step;
    if (world_w < 10 || world_h < 10) return;
    n = (u16)cols * rows;
    start = (u16)(seed % n);
    // A prime stride that does not divide n visits every candidate once.
    step = (n % 7u) ? 7 : (n % 11u) ? 11 : 1;
    walk_begin(start, n, cols, step);
    for (k = 0; k < n && trap_pit_count < want; ++k, walk_next()) {
        u8 x = (u8)(4 + (walk_x << 1));
        u8 y = (u8)(4 + (walk_y << 1));
        if (!pit_site_ok(x, y)) continue;
        set_placed(x, y, BGT_PIT);
        set_placed((u8)(x + 1), y, BGT_PIT);
        set_placed(x, (u8)(y + 1), BGT_PIT);
        set_placed((u8)(x + 1), (u8)(y + 1), BGT_PIT);
        trap_pit_count++;
    }
}

// ---- Wall traps ------------------------------------------------------------

static const i8 face_dx[4] = { 1, 1, 0, 0 };
static const i8 face_dy[4] = { 0, 0, 1, 1 };
static const i8 in_dx[4]   = { 0, 0, 1, -1 };
static const i8 in_dy[4]   = { 1, -1, 0, 0 };

// Two wall tiles facing a 2x3 apron of plain floor (the spikes fill the
// first two rows; the third keeps the bed from sealing a corridor).
static u8 wall_site_ok(u8 x, u8 y, u8 dir) {
    u8 k, d;
    i8 cx, cy;
    for (k = 0; k < 2; ++k) {
        cx = (i8)(x + face_dx[dir] * k);
        cy = (i8)(y + face_dy[dir] * k);
        if (cx < 0 || cy < 0 || cx >= (i8)world_w || cy >= (i8)world_h)
            return 0;
        if (tile_at((u8)cx, (u8)cy) != BGT_WALL) return 0;
        for (d = 1; d <= 3; ++d) {
            i8 px = (i8)(cx + in_dx[dir] * d);
            i8 py = (i8)(cy + in_dy[dir] * d);
            if (px < 0 || py < 0 || px >= (i8)world_w || py >= (i8)world_h)
                return 0;
            if (!floor_bit((u8)px, (u8)py)) return 0;
        }
    }
    for (k = 0; k < trap_wall_count; ++k) {
        u8 ddx = trap_wall_x[k] > x ? (u8)(trap_wall_x[k] - x)
            : (u8)(x - trap_wall_x[k]);
        u8 ddy = trap_wall_y[k] > y ? (u8)(trap_wall_y[k] - y)
            : (u8)(y - trap_wall_y[k]);
        if ((u8)(ddx + ddy) < 6) return 0;
    }
    if (near_hero(x, y, 6)) return 0;
    return !door_near((i8)(x - 3), (i8)(y - 3), (i8)(x + 4), (i8)(y + 4));
}

// The wall slots the spikes, shears and presses may fill: one fewer while
// a rolled pivot floor waits for its own (#1420; trap_prepare_room).
static u8 wall_cap;

static void place_walls(u8 want, u8 seed) {
    u16 n = (u16)world_w * world_h;
    u16 k, start = (u16)((u16)seed * 37u % n);
    walk_begin(start, n, world_w, 11);
    for (k = 0; k < n && trap_wall_count < want && trap_wall_count < wall_cap;
         ++k, walk_next()) {
        u8 x = walk_x;
        u8 y = walk_y;
        u8 dir;
        if (tile_at(x, y) != BGT_WALL) continue;
        for (dir = 0; dir < 4; ++dir) {
            if (!wall_site_ok(x, y, dir)) continue;
            trap_wall_x[trap_wall_count] = x;
            trap_wall_y[trap_wall_count] = y;
            trap_wall_state[trap_wall_count] = (u8)(dir << 2);   // idle
            // Staggered starts make a row of faces fire as a ripple.
            trap_wall_timer[trap_wall_count] =
                (u8)(WALL_IDLE_FRAMES - 24 - trap_wall_count * 30);
            set_placed(x, y, BGT_ARROW_TRAP);
            set_placed((u8)(x + face_dx[dir]), (u8)(y + face_dy[dir]),
                BGT_ARROW_TRAP);
            trap_wall_count++;
            break;
        }
    }
}

// Set by wall_paint (which waits for VBlank), cleared every room pass: the
// hole cells (#1379) skip their repaint in a pass that already waited. A
// flag, not trap_wall_tick's return, which other hazards use for a hit.
static u8 trap_repainted;

static void wall_paint(u8 i, u8 phase) {
    u8 x = trap_wall_x[i], y = trap_wall_y[i], dir = trap_wall_state[i] >> 2;
    u8 k, d;
    u8 face_attr = phase ? BGPAL_CRACK : BGPAL_WALL;
    trap_repainted = 1;
    wait_vbl_done();
    for (k = 0; k < 2; ++k) {
        u8 fx = (u8)(x + face_dx[dir] * k);
        u8 fy = (u8)(y + face_dy[dir] * k);
        put_live(fx, fy, BGT_ARROW_TRAP, face_attr);
        if (phase == 1) continue;
        for (d = 1; d <= 2; ++d) {
            u8 px = (u8)(fx + in_dx[dir] * d);
            u8 py = (u8)(fy + in_dy[dir] * d);
            if (phase == 2) put_live(px, py, BGT_SPIKES, BGPAL_CRACK);
            else put_live(px, py, BGT_FLOOR, BGPAL_FLOOR);
        }
    }
}

static u8 press_tick(u8 i);
static u8 shears_tick(u8 i);

// Returns 1 when a press came down on the hero and the hit is fatal.
static u8 trap_wall_tick(void) {
    u8 i, kind, fatal = 0;
    // Presses and shears draw without waiting for VBlank (a few tiles a
    // frame), so every one of them steps each frame.
    for (i = 0; i < trap_wall_count; ++i) {
        kind = trap_wall_state[i] & TRAP_KIND_MASK;
        if (kind == TRAP_KIND_PRESS) fatal |= press_tick(i);
        else if (kind == TRAP_KIND_SHEARS) shears_tick(i);
        else if (kind == TRAP_KIND_PENDULUM) fatal |= trap_pendulum_tick(i);
        else if (kind == TRAP_KIND_PIVOT) trap_pivot_tick(i);
        else if (kind == TRAP_KIND_FAULT) fatal |= trap_fault_tick(i);
    }
    for (i = 0; i < trap_wall_count; ++i) {
        u8 phase = trap_wall_state[i] & 3;
        u8 limit = phase == 0 ? WALL_IDLE_FRAMES
            : phase == 1 ? WALL_WARN_FRAMES : WALL_OUT_FRAMES;
        if (trap_wall_state[i] & TRAP_KIND_MASK) continue;
        if (++trap_wall_timer[i] < limit) continue;
        trap_wall_timer[i] = 0;
        phase = phase == 2 ? 0 : (u8)(phase + 1);
        trap_wall_state[i] = (u8)((trap_wall_state[i] & 0x0C) | phase);
        wall_paint(i, phase);
        if (phase == 1) sfx_play(SFX_TICK);
        else if (phase == 2) sfx_play(SFX_HIT);
        // One repaint a frame keeps a ripple from stalling the loop.
        break;
    }
    return fatal;
}

// ---- Crusher presses (#1372) ----------------------------------------------
// A 2x2 plate of grey cracked floor. On its beat the plate glows amber with
// a click (longer than a dodge-dash), then the press slams down as a solid
// 2x2 block, rests, and lifts. Feet caught under it lose a heart; anyone
// else it brushes is shoved clear. It never lands on an enemy or a pickup:
// it waits in its warning until the spot is clear.

#define PRESS_UP_FRAMES   88
#define PRESS_WARN_FRAMES 44
#define PRESS_DOWN_FRAMES 40
#define PRESS_WAIT_MAX    60   // extra warning frames while a body is under it
#define PRESS_DAMAGE       2   // half hearts: one heart

// Same window as a pit: the block always leaves a two-tile lane round it.
static u8 press_site_ok(u8 x, u8 y) {
    u8 k;
    if (!pit_site_ok(x, y)) return 0;
    for (k = 0; k < trap_wall_count; ++k) {
        u8 ddx = trap_wall_x[k] > x ? (u8)(trap_wall_x[k] - x)
            : (u8)(x - trap_wall_x[k]);
        u8 ddy = trap_wall_y[k] > y ? (u8)(trap_wall_y[k] - y)
            : (u8)(y - trap_wall_y[k]);
        if ((u8)(ddx + ddy) < 6) return 0;
    }
    return 1;
}

static void press_paint(u8 i, u8 phase) {
    u8 x = trap_wall_x[i], y = trap_wall_y[i];
    u8 tile = phase == 2 ? BGT_PILLAR : BGT_FLOOR2;
    u8 attr = phase == 1 ? BGPAL_CRACK : BGPAL_WALL;
    put_live(x, y, tile, attr);
    put_live((u8)(x + 1), y, tile, attr);
    put_live(x, (u8)(y + 1), tile, attr);
    put_live((u8)(x + 1), (u8)(y + 1), tile, attr);
}

static void place_presses(u8 want, u8 seed) {
    u8 cols = (u8)((world_w - 6) >> 1);
    u8 rows = (u8)((world_h - 6) >> 1);
    u16 n, k, start;
    u8 step;
    if (world_w < 10 || world_h < 10) return;
    n = (u16)cols * rows;
    start = (u16)(seed % n);
    step = (n % 7u) ? 7 : (n % 11u) ? 11 : 1;
    walk_begin(start, n, cols, step);
    for (k = 0; k < n && want && trap_wall_count < wall_cap;
         ++k, walk_next()) {
        u8 x = (u8)(4 + (walk_x << 1));
        u8 y = (u8)(4 + (walk_y << 1));
        u8 i;
        if (!press_site_ok(x, y)) continue;
        i = trap_wall_count++;
        trap_wall_x[i] = x;
        trap_wall_y[i] = y;
        // Phase 3 asks the first frame to tint the plate (the room is not
        // on screen yet).
        trap_wall_state[i] = TRAP_KIND_PRESS | 3;
        // Presses in one room slam on a staggered beat.
        trap_wall_timer[i] = (u8)(want * 26u);
        set_placed(x, y, BGT_FLOOR2);
        set_placed((u8)(x + 1), y, BGT_FLOOR2);
        set_placed(x, (u8)(y + 1), BGT_FLOOR2);
        set_placed((u8)(x + 1), (u8)(y + 1), BGT_FLOOR2);
        want--;
    }
}

// Where to put a hero the press is landing on: the nearest clear spot just
// off one of the block's four sides. 0 when there is none.
static u8 press_eject(i16 bx, i16 by, ppos_t *ox, ppos_t *oy) {
    i16 cand_x[4], cand_y[4];
    u16 dist[4];
    u8 i, j, best;
    i16 px = (i16)player.x, py = (i16)player.y;
    cand_x[0] = bx - 14; cand_y[0] = py;          // left
    cand_x[1] = bx + 14; cand_y[1] = py;          // right
    cand_x[2] = px;      cand_y[2] = by - 16;     // above
    cand_x[3] = px;      cand_y[3] = by + 16;     // below
    for (i = 0; i < 4; ++i) {
        i16 dx = cand_x[i] - px, dy = cand_y[i] - py;
        dist[i] = (u16)((dx < 0 ? -dx : dx) + (dy < 0 ? -dy : dy));
    }
    for (j = 0; j < 4; ++j) {
        best = 0xFF;
        for (i = 0; i < 4; ++i)
            if (dist[i] != 0xFFFF && (best == 0xFF || dist[i] < dist[best]))
                best = i;
        if (best == 0xFF) break;
        dist[best] = 0xFFFF;
        if (cand_x[best] < 0 || cand_y[best] < 0) continue;
        if (room_tile_at_px(cand_x[best] + 8, cand_y[best] + 12) == BGT_PIT)
            continue;
        if (room_player_position_clear(cand_x[best], cand_y[best])) {
            *ox = (ppos_t)cand_x[best];
            *oy = (ppos_t)cand_y[best];
            return 1;
        }
    }
    return 0;
}

// The press lands. Returns 0 when it cannot (a body under it, or a hero it
// could not shove clear), 1 when it is down, 3 when it is down and the hit
// killed the hero.
static u8 press_slam(u8 i) {
    u8 x = trap_wall_x[i], y = trap_wall_y[i];
    i16 bx = (i16)x << 3, by = (i16)y << 3;
    i16 px = (i16)player.x, py = (i16)player.y;
    ppos_t ex = 0, ey = 0;
    u8 hero_under, crushed;
    if (body_near(x, y, (u8)(x + 1), (u8)(y + 1))) return 0;
    // The hero's collision body is x+2..x+13, y..y+15.
    hero_under = px + 13 >= bx && px + 2 < bx + 16
        && py + 15 >= by && py < by + 16;
    crushed = hero_under && px + 8 >= bx && px + 8 < bx + 16
        && py + 12 >= by && py + 12 < by + 16;
    if (hero_under && !press_eject(bx, by, &ex, &ey)) return 0;
    press_paint(i, 2);
    sfx_play(SFX_HIT);
    room_shake(1, 4);
    if (!hero_under) return 1;
    player.x = ex;
    player.y = ey;
    trap_safe_x = ex;
    trap_safe_y = ey;
    if (!crushed || player.iframes) return 1;
    g_hitstop = 2;
    room_shake(2, 10);
    sfx_play(SFX_HURT);
    if (player.hp > PRESS_DAMAGE) {
        player.hp = (u8)(player.hp - PRESS_DAMAGE);
        player.iframes = 60;
        hud_redraw_hp();
        return 1;
    }
    player.hp = 0;
    if (pickup_try_phoenix_revive()) {
        if (player.iframes < 120) player.iframes = 120;
        return 1;
    }
    return 3;
}

static u8 press_tick(u8 i) {
    u8 state = trap_wall_state[i];
    u8 phase = state & 3;
    u8 t = ++trap_wall_timer[i];
    if (phase == 3) {
        press_paint(i, 0);
        trap_wall_state[i] = (u8)(state & ~3);
        return 0;
    }
    if (phase == 0) {
        if (t < PRESS_UP_FRAMES) return 0;
        phase = 1;
        press_paint(i, 1);
        sfx_play(SFX_TICK);
    } else if (phase == 1) {
        u8 r;
        if (t < PRESS_WARN_FRAMES) return 0;
        r = press_slam(i);
        if (!r) {
            // Something is under it: keep warning, then give the beat up.
            if (t < (u8)(PRESS_WARN_FRAMES + PRESS_WAIT_MAX)) return 0;
            phase = 0;
            press_paint(i, 0);
        } else {
            phase = 2;
            trap_wall_timer[i] = 0;
            trap_wall_state[i] = (u8)((state & ~3) | phase);
            return (u8)(r >> 1);
        }
    } else {
        if (t < PRESS_DOWN_FRAMES) return 0;
        phase = 0;
        press_paint(i, 0);
    }
    trap_wall_timer[i] = 0;
    trap_wall_state[i] = (u8)((state & ~3) | phase);
    return 0;
}

// ---- Door shears (#1373) --------------------------------------------------
// A solid 2x2 housing sits beside a doorway's lane, two and three tiles in
// from the door. Stepping into the lane sets it off once: the housing
// glints amber with a click, then a 2x2 bed of blade spikes runs across the
// lane at a tile a frame, holds on the far side, and creeps back. While it
// holds, creeps back and rests, the lane is safe: bait it, then walk through.

#define SHEAR_WARN_FRAMES 14
#define SHEAR_RUN          8   // tiles the blade travels
#define SHEAR_HOLD_FRAMES 20
#define SHEAR_BACK_STEP    4   // frames per tile on the way back
#define SHEAR_REST_FRAMES 70

// Cell a (0 = the housing's anchor column/row along the run, increasing
// along the run) and k (0 or 1 across it) of shears slot i.
static u8 shear_cx(u8 i, i8 a, i8 k) {
    u8 dir = (trap_wall_state[i] >> 2) & 3;
    return (u8)((i8)trap_wall_x[i] + in_dx[dir] * a + face_dx[dir] * k);
}
static u8 shear_cy(u8 i, i8 a, i8 k) {
    u8 dir = (trap_wall_state[i] >> 2) & 3;
    return (u8)((i8)trap_wall_y[i] + in_dy[dir] * a + face_dy[dir] * k);
}

// Draws the run cells from..to (inclusive) with the blade at offset o:
// the housing at rest, spikes out on the floor, floor elsewhere.
static void shear_draw(u8 i, u8 from, u8 to, u8 o, u8 attr_rest) {
    u8 a, k;
    for (a = from; a <= to; ++a)
        for (k = 0; k < 2; ++k) {
            u8 cx = shear_cx(i, (i8)a, (i8)k), cy = shear_cy(i, (i8)a, (i8)k);
            if (a == o || a == (u8)(o + 1)) {
                if (o == 0) put_live(cx, cy, BGT_ARROW_TRAP, attr_rest);
                else put_live(cx, cy, BGT_SPIKES, BGPAL_CRACK);
            } else {
                put_live(cx, cy, BGT_FLOOR, BGPAL_FLOOR);
            }
        }
}

static u8 shear_offset(u8 phase, u8 t) {
    if (phase == 2) return t > SHEAR_RUN ? SHEAR_RUN : t;
    if (phase == 3) {
        u8 back = (u8)(t / SHEAR_BACK_STEP);
        return back >= SHEAR_RUN ? 0 : (u8)(SHEAR_RUN - back);
    }
    return 0;
}

// The doorway lane: the door's two cells across, one to six tiles in.
static u8 hero_in_lane(u8 i) {
    u8 hx = (u8)((player.x + 8) >> 3);
    u8 hy = (u8)((player.y + 12) >> 3);
    u8 dir = (trap_wall_state[i] >> 2) & 3;
    // The lane crosses the run at its cells 4 and 5 (the door's two cells),
    // and runs inward across k from the border.
    i8 a, k;
    if (dir < 2) {   // run along y: the door is on the left or right edge
        a = (i8)((i8)hy - (i8)trap_wall_y[i]);
        if (dir == 1) a = (i8)-a;
        k = (i8)((i8)hx - (i8)trap_wall_x[i]);
        if (trap_wall_x[i] > 4) k = (i8)(1 - k);   // right edge: mirror
    } else {
        a = (i8)((i8)hx - (i8)trap_wall_x[i]);
        if (dir == 3) a = (i8)-a;
        k = (i8)((i8)hy - (i8)trap_wall_y[i]);
        if (trap_wall_y[i] > 4) k = (i8)(1 - k);   // bottom edge: mirror
    }
    // k = -1 is the row between door and run; k 2..4 the approach inside.
    return a >= 3 && a <= 6 && k >= -1 && k <= 4;
}

static u8 shears_tick(u8 i) {
    u8 state = trap_wall_state[i];
    u8 phase = state & 3;
    u8 in_lane = hero_in_lane(i);
    u8 was = state & TRAP_IN_LANE;
    u8 t = trap_wall_timer[i];
    u8 o_old = shear_offset(phase, t), o_new;
    state = (u8)(in_lane ? (state | TRAP_IN_LANE) : (state & ~TRAP_IN_LANE));
    if (t != 0xFF) t++;
    if (phase == 0) {
        if (t >= SHEAR_REST_FRAMES && in_lane && !was) {
            phase = 1;
            t = 0;
            shear_draw(i, 0, 1, 0, BGPAL_CRACK);
            sfx_play(SFX_TICK);
        }
    } else if (phase == 1) {
        if (t >= SHEAR_WARN_FRAMES) {
            phase = 2;
            t = 0;
            sfx_play(SFX_DASH);
        }
    } else if (phase == 2) {
        if (t >= (u8)(SHEAR_RUN + SHEAR_HOLD_FRAMES)) {
            phase = 3;
            t = 0;
        }
    } else if (shear_offset(3, t) == 0) {
        phase = 0;
        t = 0;
        shear_draw(i, 0, 2, 0, BGPAL_WALL);
        o_old = 0;
    }
    o_new = shear_offset(phase, t);
    if (o_new != o_old) {
        u8 lo = o_new < o_old ? o_new : o_old;
        u8 hi = (u8)((o_new > o_old ? o_new : o_old) + 1);
        shear_draw(i, lo, hi, o_new, BGPAL_WALL);
    }
    trap_wall_timer[i] = t;
    trap_wall_state[i] = (u8)((state & ~3) | phase);
    return 0;
}

// Run cells a = -1..SHEAR_RUN+2 by k = -1..2 must be plain floor: the
// blade's whole path, a floor ring round it, and nothing else's trap.
static u8 shear_site_ok(u8 i) {
    i8 a, k;
    for (a = -1; a <= SHEAR_RUN + 2; ++a)
        for (k = -1; k <= 2; ++k) {
            u8 cx = shear_cx(i, a, k), cy = shear_cy(i, a, k);
            if (cx >= world_w || cy >= world_h) return 0;
            if (!floor_bit(cx, cy)) return 0;
        }
    return !body_near(shear_cx(i, 0, 0) < shear_cx(i, 1, 1)
            ? shear_cx(i, 0, 0) : shear_cx(i, 1, 1),
        shear_cy(i, 0, 0) < shear_cy(i, 1, 1)
            ? shear_cy(i, 0, 0) : shear_cy(i, 1, 1),
        shear_cx(i, 0, 0) > shear_cx(i, 1, 1)
            ? shear_cx(i, 0, 0) : shear_cx(i, 1, 1),
        shear_cy(i, 0, 0) > shear_cy(i, 1, 1)
            ? shear_cy(i, 0, 0) : shear_cy(i, 1, 1));
}

// Try a housing for the door whose first cell is (dx, dy) on the border
// edge `edge` (0 top, 1 bottom, 2 left, 3 right), on side `side` of the
// lane. Takes the next free slot on success.
static u8 try_shears(u8 dx, u8 dy, u8 edge, u8 side) {
    u8 i = trap_wall_count, ax, ay, dir;
    if (edge < 2) {
        // Door across the top or bottom: the blade runs along x on rows
        // two and three in from the border.
        ay = edge == 0 ? 2 : (u8)(world_h - 4);
        if (side == 0) { ax = (u8)(dx - 4); dir = 2; }
        else { ax = (u8)(dx + 5); dir = 3; }
        if (dx < 6 || (u8)(dx + 7) >= world_w) return 0;
    } else {
        ax = edge == 2 ? 2 : (u8)(world_w - 4);
        if (side == 0) { ay = (u8)(dy - 4); dir = 0; }
        else { ay = (u8)(dy + 5); dir = 1; }
        if (dy < 6 || (u8)(dy + 7) >= world_h) return 0;
    }
    trap_wall_x[i] = ax;
    trap_wall_y[i] = ay;
    trap_wall_state[i] = (u8)(TRAP_KIND_SHEARS | (dir << 2));
    if (!shear_site_ok(i)) return 0;
    trap_wall_timer[i] = SHEAR_REST_FRAMES;
    if (hero_in_lane(i)) trap_wall_state[i] |= TRAP_IN_LANE;
    set_placed(shear_cx(i, 0, 0), shear_cy(i, 0, 0), BGT_ARROW_TRAP);
    set_placed(shear_cx(i, 0, 1), shear_cy(i, 0, 1), BGT_ARROW_TRAP);
    set_placed(shear_cx(i, 1, 0), shear_cy(i, 1, 0), BGT_ARROW_TRAP);
    set_placed(shear_cx(i, 1, 1), shear_cy(i, 1, 1), BGT_ARROW_TRAP);
    trap_wall_count++;
    return 1;
}

// Doors are two-cell runs of BGT_DOOR on the border. Never the door the
// hero just came through (nor any within eight tiles of the hero).
// Where the edge walk stopped: a retry after the held pivot slot (#1420)
// goes on from the next edge, as one uncapped pass would have.
static u8 shear_next;

static void place_shears(u8 want, u8 seed) {
    u8 edge, p, len, n;
    for (n = shear_next; n < 4 && want && trap_wall_count < wall_cap; ++n) {
        edge = (u8)((seed + n) & 3);
        len = edge < 2 ? world_w : world_h;
        for (p = 1; (u8)(p + 1) < len; ++p) {
            u8 dx, dy;
            if (edge < 2) { dx = p; dy = edge == 0 ? 0 : (u8)(world_h - 1); }
            else { dy = p; dx = edge == 2 ? 0 : (u8)(world_w - 1); }
            if (tile_at(dx, dy) != BGT_DOOR) continue;
            if (edge < 2 ? tile_at((u8)(dx - 1), dy) == BGT_DOOR
                : tile_at(dx, (u8)(dy - 1)) == BGT_DOOR) continue;
            if (near_hero(dx, dy, 9)) continue;
            if (try_shears(dx, dy, edge, (u8)((seed >> 3) & 1))
                || try_shears(dx, dy, edge, (u8)(((seed >> 3) & 1) ^ 1))) {
                want--;
                break;
            }
        }
    }
    shear_next = n;
}

// ---- Wall slot footprints (#1381) -------------------------------------------

// The tiles wall slot i ever touches, at rest, warning or moving, as an
// inclusive box (x0, y0, x1, y1). A hazard placed after the traps (the
// drift lanes) keeps clear of a slot by its box: at rest a press plate is
// plain FLOOR2 and a shear's run is floor, so their tiles do not show them.
// A kind this does not know answers the whole room, so a caller lays
// nothing beside it until it is taught.
void trap_slot_box(u8 i, u8 *box) BANKED {
    i16 x = trap_wall_x[i], y = trap_wall_y[i];
    u8 dir = (u8)((trap_wall_state[i] >> 2) & 3);
    i16 ax = x, ay = y, bx, by;
    switch (trap_wall_state[i] & TRAP_KIND_MASK) {
    case TRAP_KIND_WALL:      // two faces and the spike apron, three deep
        bx = x + face_dx[dir] + in_dx[dir] * 3;
        by = y + face_dy[dir] + in_dy[dir] * 3;
        break;
    case TRAP_KIND_PRESS:     // the 2x2 plate
        bx = x + 1;
        by = y + 1;
        break;
    case TRAP_KIND_SHEARS:    // the housing and the blade's whole run
        bx = x + in_dx[dir] * (SHEAR_RUN + 1) + face_dx[dir];
        by = y + in_dy[dir] * (SHEAR_RUN + 1) + face_dy[dir];
        break;
    case TRAP_KIND_PENDULUM:  // the swing (3 tiles from the pivot) and head
        ax = x - 3; ay = y - 3; bx = x + 4; by = y + 4;
        break;
    case TRAP_KIND_PIVOT:     // the 4x4 section and the tile around it
        ax = x - 1; ay = y - 1; bx = x + 4; by = y + 4;
        break;
    case TRAP_KIND_FAULT:     // claims nothing: it cracks plain floor only,
        // and a drift lane's tiles are not plain floor, so the two share a
        // room. (255,255) lies outside every room, so no margin reaches it.
        ax = ay = bx = by = 255;
        break;
    default:                  // an unknown kind claims the whole room
        ax = ay = 0; bx = by = 255;
        break;
    }
    if (bx < ax) { i16 t = ax; ax = bx; bx = t; }
    if (by < ay) { i16 t = ay; ay = by; by = t; }
    box[0] = ax < 0 ? 0 : (u8)ax;
    box[1] = ay < 0 ? 0 : (u8)ay;
    box[2] = bx > 255 ? 255 : (u8)bx;
    box[3] = by > 255 ? 255 : (u8)by;
}

// A floor hazard placed after the traps (magma swells, spike wheels, thorn
// blooms; #1439) keeps its box, inclusive tiles x0..x1, y0..y1, off every
// wall slot's footprint and every Glare Sentry dome. A press plate and the
// floor under a shear's run or a pendulum's swing read as plain floor, so
// the placers' tile tests cannot see them. 1 when the box is clear.
u8 trap_box_clear(u8 x0, u8 y0, u8 x1, u8 y1) BANKED {
    u8 k, b[4];
    for (k = 0; k < trap_wall_count; ++k) {
        trap_slot_box(k, b);
        if (b[0] <= x1 && x0 <= b[2] && b[1] <= y1 && y0 <= b[3]) return 0;
    }
    for (k = 0; k < trap_sentry_count; ++k) {
        u8 sx = SENTRY_S->x[k], sy = SENTRY_S->y[k];
        if (sx <= x1 && x0 <= (u8)(sx + 1) && sy <= y1 && y0 <= (u8)(sy + 1))
            return 0;
    }
    return 1;
}

// ---- Glare Sentries (#1377) ---------------------------------------------------

// A 2x2 dome needs the pit's 6x6 window of plain floor (a two-tile lane runs
// all round it, so it never cuts a route). It keeps six tiles from every
// door and ten from where the hero arrives, so a room never opens on a lock;
// two tiles from any monster or pickup (an enemy's spawn ring); four from
// a wall trap's face, whose spike bed would overwrite it; and ten from the
// other sentry.
static u8 sentry_site_ok(u8 x, u8 y) {
    u8 k;
    if (x < 4 || y < 4 || (u8)(x + 6) > world_w || (u8)(y + 6) > world_h)
        return 0;
    if (x == 8 || x == 10 || y == 8) return 0;
    if (!floor_box_ok((u8)(x - 2), (u8)(y - 2), (u8)(x + 3), (u8)(y + 3)))
        return 0;
    if (near_hero((u8)(x + 1), (u8)(y + 1), 10)) return 0;
    if (body_near((u8)(x - 2), (u8)(y - 2), (u8)(x + 3), (u8)(y + 3)))
        return 0;
    for (k = 0; k < trap_wall_count; ++k) {
        u8 ddx = trap_wall_x[k] > x ? (u8)(trap_wall_x[k] - x)
            : (u8)(x - trap_wall_x[k]);
        u8 ddy = trap_wall_y[k] > y ? (u8)(trap_wall_y[k] - y)
            : (u8)(y - trap_wall_y[k]);
        if ((u8)(ddx + ddy) < 5) return 0;
        // A pivot floor (placed before the domes since #1420) keeps its 4x4
        // section and walkway to itself: the dome's window stays out of the
        // 8x8 box (px-2, py-2)-(px+5, py+5), which holds both of #1421's
        // 6x8 and 8x6 walkways.
        if ((trap_wall_state[k] & TRAP_KIND_MASK) == TRAP_KIND_PIVOT
            && (u8)(x + 3) >= (u8)(trap_wall_x[k] - 2)
            && (u8)(x - 2) <= (u8)(trap_wall_x[k] + 5)
            && (u8)(y + 3) >= (u8)(trap_wall_y[k] - 2)
            && (u8)(y - 2) <= (u8)(trap_wall_y[k] + 5)) return 0;
    }
    for (k = 0; k < trap_sentry_count; ++k) {
        u8 ddx = SENTRY_S->x[k] > x ? (u8)(SENTRY_S->x[k] - x)
            : (u8)(x - SENTRY_S->x[k]);
        u8 ddy = SENTRY_S->y[k] > y ? (u8)(SENTRY_S->y[k] - y)
            : (u8)(y - SENTRY_S->y[k]);
        if ((u8)(ddx + ddy) < 10) return 0;
    }
    return !door_near((i8)(x - 6), (i8)(y - 6), (i8)(x + 7), (i8)(y + 7));
}

static void place_sentries(u8 want, u8 seed) {
    u8 cols = (u8)((world_w - 8) >> 1); // even x from 4
    u8 rows = (u8)((world_h - 8) >> 1); // even y from 4
    u16 n, k, start;
    u8 step;
    // The Basilisks' and Fuse Hurler's blast art owns bank-1 OBJ 26..39, the
    // eye's 37..39 among them. The room build (new_monsters_post_spawn) has
    // already loaded it by now when one of them is in the room.
    if (world_w < 12 || world_h < 12 || bas_art_have) return;
    n = (u16)cols * rows;
    start = (u16)(seed % n);
    step = (n % 7u) ? 7 : (n % 11u) ? 11 : 1;
    walk_begin(start, n, cols, step);
    for (k = 0; k < n && trap_sentry_count < want; ++k, walk_next()) {
        u8 x = (u8)(4 + (walk_x << 1));
        u8 y = (u8)(4 + (walk_y << 1));
        u8 s;
        if (!sentry_site_ok(x, y)) continue;
        s = trap_sentry_count;
        set_placed(x, y, BGT_SENTRY);
        set_placed((u8)(x + 1), y, BGT_SENTRY);
        set_placed(x, (u8)(y + 1), BGT_SENTRY);
        set_placed((u8)(x + 1), (u8)(y + 1), BGT_SENTRY);
        SENTRY_S->x[s] = x;
        SENTRY_S->y[s] = y;
        // A seeded starting heading; the two never sweep in step.
        SENTRY_S->head[s] = (u8)(seed + s * 128u);
        SENTRY_S->phase[s] = SENTRY_PHASE_SWEEP;
        SENTRY_S->timer[s] = 0;
        SENTRY_S->bolt[s] = 0xFF;
        trap_sentry_count++;
    }
    if (trap_sentry_count) trap_sentry_load_art();
}

// ---- Room preparation --------------------------------------------------------

static u8 traps_allowed(void) {
    u8 local;
    // Only the scrolling 31x31 dungeon fields (every combat and objective
    // cell) host traps: trap_pit_flips flips the pit quarters there, and the
    // compact renderer (room_render.c, a full bank) has no pit attributes.
    if (!procgen_current_room_is_large
        || run_state.world_mode || RUN_ROOM_IS_TOWN(run_state.room_counter)
        || rush_active
        || procgen_current_room_is_boss || run_state.secret_pending
        || run_state_is_shop() || run_state_is_sanctuary()
        || run_state.bosses_beaten == 0
        || room_encounter_kind == ENCOUNTER_HUNT
        || room_stage_event_kind != STAGE_EVENT_NONE
        || room_puzzle_kind != PUZZLE_NONE
        || room_hidden_secret_kind != HIDDEN_SECRET_NONE
        || room_hidden_secret_restored
        || law_lock_has_altar) return 0;
    local = run_state_dungeon_local();
    // The relic cache is a reward room: no pit under the claim. A Warden's
    // court is an authored mini-boss fight: its dashes and volleys are tuned
    // for open floor, so no traps there either.
    return local != run_state_dungeon_entry_cell() && local >= 2
        && local != run_state_dungeon_cache_cell()
        && local != run_state.mission_warden_cell
        && local != run_state.mission_deep_warden_cell;
}

void trap_prepare_room(void) BANKED {
    u8 r, stage, pits = 0, walls = 0, presses = 0, shears = 0, pend = 0;
    u8 sentries = 0, pivot = 0, fault = 0, fields = 0;
    u8 placed_walls, placed_shears, placed_presses;
    trap_holes.count = 0;   // its own WRAM, safe to clear in a boss room
    trap_pend_live = trap_pivot_live = 0;   // every room build, boss rooms included
    entity_oam_top = 40;
    // The sentry count is its own byte, so it is dropped in every room.
    trap_sentry_count = 0;
    // A boss room never has traps, and its arena camera and Colossus parts
    // share the trap bytes (spawn_reach.h): write nothing else there.
    if (procgen_current_room_is_boss) return;
    trap_pit_count = trap_wall_count = 0;
    TRAP_S->fall_grace = 0;
    trap_safe_x = player.x;
    trap_safe_y = player.y;
    // Cheap gates first: this runs on every room entry, seam streams too.
    if (run_state.world_mode || !run_state.bosses_beaten) return;
    stage = run_state.bosses_beaten > 8 ? 8 : run_state.bosses_beaten;
    r = trap_hash(0);
    // Dungeon 2 meets wall spikes alone in about a quarter of its rooms.
    // From Ember Depths on, two rooms in five carry a trap, pits or spikes,
    // and from Shadow Keep some rooms carry both.
    if (stage == 1) {
        if ((r & 3) == 0) walls = 2;
    } else if ((u8)(r % 5) < 2) {
        if (r & 0x20) pits = (u8)(1 + (stage >= 4) + (stage >= 7));
        else walls = (u8)(2 + (stage >= 4) + (stage >= 7));
        if (stage >= 5 && (r & 0x40)) {
            if (!pits) pits = 1;
            if (!walls) walls = 2;
        }
    }
    // The timed hazards roll on their own (#1371), so the pit and wall
    // rooms above stay as they were. Presses: a room in four from Verdant
    // Hollow, two or three of them later. Door shears: a room in four from
    // Ember Depths, both sides of the room from Shadow Keep. They share the
    // four wall slots, which wall spikes fill first.
    r = trap_hash(3);
    if ((r & 3) == 0) presses = (u8)(1 + (stage >= 4) + (stage >= 7));
    if (stage >= 2 && (r & 0x30) == 0x10) shears = (u8)(1 + (stage >= 6));
    // A pendulum blade (#1375): a room in four from Frost Vault, one at
    // most, after the other traps, in a slot they left free. Never beside
    // the new monsters (their art and specialists share its tiles and OAM).
    r = trap_hash(6);
    // Not in a mini-boss room: the late mini-boss ring draws up to OAM 34.
    if (stage >= 3 && (r & 3) == 1 && !run_state_is_miniboss()) pend = 1;
    // Glare Sentries (#1377), rolled apart from the pits and spikes: from
    // Ember Depths on, three rooms in five roll one (two in one of those
    // three from the Golden Temple on); the room rules and open floor leave
    // fewer. None in the Frost Vault, whose ice already makes dodging a bolt
    // a skating lesson. trap_hash is linear (XOR and shifts), so any one of
    // its bits is the same fixed pattern of cells in every run, flipped at
    // most; a remainder by 5 is not, and varies the rooms with the seed.
    if (stage >= 2 && stage != 3) {
        u8 s = (u8)(trap_hash(8) % 5);
        if (s < 3) sentries = (u8)(1 + (stage >= 6 && s == 0));
    }
    // A pivot floor (#1378): a room in four from Toxic Mire (never in
    // Frost Vault), one at most, never with a pendulum.
    r = trap_hash(TRAP_SALT_PIVOT_ROLL);
    // The post-win descent repeats the themes, so test the theme for Frost.
    if (stage >= 4 && (r & 3) == 2 && !pend
        && (u8)(run_state.bosses_beaten % 9u) != 3) pivot = 1;
    // A fault line (#1382): a room in three of the rest from Toxic Mire
    // (never in Frost Vault), one at most, never with a pendulum or a pivot
    // floor, so a room has one big set-piece.
    r = trap_hash(TRAP_SALT_FAULT_ROLL);
    if (stage >= 4 && !pend && !pivot && (u8)(r % 3u) == 0
        && (u8)(run_state.bosses_beaten % 9u) != 3) fault = 1;
    // Pit fields (#1379, trap_holes.c), on their own roll from Ember Depths,
    // more often each dungeon: 2 rooms in 16 there, 6 from Golden Temple.
    if (stage >= 2) {
        u8 f = trap_hash(TRAP_SALT_HOLE_FIELD);
        if ((u8)(f & 15) < (stage >= 6 ? 6 : stage))
            fields = (u8)(1 + (stage >= 6 && (f & 0x80)));
    }
    if (!(u8)(pits | walls | presses | shears | pend | sentries | pivot | fault
              | fields)) return;
    if (!traps_allowed()) return;
    world_w = (u8)(room_world_width >> 3);
    world_h = (u8)(room_world_height >> 3);
    // The placement order (#1420). Every roll above keeps its own salt, so
    // this decides where traps go, never which rooms roll them.
    //  1. Pit fields (they need the most open floor; each counts as a pit),
    //     then pits (tiles, no slot).
    //  2. Wall spikes, door shears, presses: the four wall slots, spikes
    //     first. A rolled pivot floor holds one slot back from them.
    //  3. The pivot floor, in that slot. If it finds no site, the placers
    //     the held slot stopped go again, in the same order and salts.
    //  4. Sentry domes (tiles; they keep out of a pivot's walkway box).
    //  5. The pendulum and the fault line, in a slot left free (neither
    //     rolls with a pivot).
    wall_cap = pivot ? (u8)(TRAP_WALL_MAX - 1) : TRAP_WALL_MAX;
    shear_next = 0;
    // The placers read a floor map (#1438), built row by row on first use.
    if ((u8)(fields | pits | walls | shears | presses | sentries))
        floor_bits_build();
    if (fields)
        trap_holes_place(stage, fields, trap_hash(TRAP_SALT_HOLE_FIELD),
            trap_hash(TRAP_SALT_HOLE_CELL));
    if (pits) place_pits((u8)(trap_pit_count + pits), trap_hash(1));
    if (walls) place_walls(walls, trap_hash(2));
    placed_walls = trap_wall_count;
    if (shears) place_shears(shears, trap_hash(4));
    placed_shears = (u8)(trap_wall_count - placed_walls);
    if (presses) place_presses(presses, trap_hash(5));
    placed_presses = (u8)(trap_wall_count - placed_walls - placed_shears);
    if (pivot) {
        u8 held = trap_wall_count == wall_cap;
        trap_pivot_place(trap_hash(TRAP_SALT_PIVOT_PLACE));
        wall_cap = TRAP_WALL_MAX;
        if (held && !trap_pivot_live) {
            // The held slot is free again: whoever it stopped goes on.
            // place_walls counts slots in all; the others count their own.
            if (placed_walls < walls)
                place_walls((u8)(trap_wall_count + walls - placed_walls),
                    trap_hash(2));
            if (placed_shears < shears)
                place_shears((u8)(shears - placed_shears), trap_hash(4));
            if (placed_presses < presses)
                place_presses((u8)(presses - placed_presses), trap_hash(5));
        }
    }
    // Sentry domes are tiles, so the pendulum's floor test steers clear.
    if (sentries) place_sentries(sentries, trap_hash(9));
    trap_floor_bits_live = 0;   // the placers below read tiles
    if (pend) trap_pendulum_place(trap_hash(7));
    if (fault) trap_fault_place(trap_hash(TRAP_SALT_FAULT_PLACE));
}

// ---- Falling -------------------------------------------------------------------

static u8 pit_under(ppos_t x, ppos_t y) {
    return room_tile_at_px(x + 8, y + 12) == BGT_PIT;
}

static void climb_out(u8 grace) {
    if (!pit_under(trap_safe_x, trap_safe_y)
        && room_player_position_clear(trap_safe_x, trap_safe_y)) {
        player.x = trap_safe_x;
        player.y = trap_safe_y;
    } else {
        trap_holes_stumble_off();
        trap_safe_x = player.x;
        trap_safe_y = player.y;
    }
    if (player.iframes < grace) player.iframes = grace;
    // A held direction would walk straight back in; for a moment the lip
    // just pushes the hero back to solid ground.
    TRAP_S->fall_grace = 60;
}

static u8 trap_pit_fall(void) {
    if (TRAP_HERO_CROSSES_PITS()) return 0;
    room_shake(2, 14);
    sfx_play(SFX_HURT);
    // Easy keeps falls recoverable while a heart remains, like its collapsing
    // floor: one heart, back to the last solid footing.
    if (RUN_IS_EASY() && player.hp > 2) {
        player.hp = (u8)(player.hp - 2);
        hud_redraw_hp();
        climb_out(60);
        return 0;
    }
    player.hp = 0;
    if (pickup_try_phoenix_revive()) {
        // The revive restores half the hearts and 120 i-frames; the hero
        // wakes on the last solid ground instead of at the bottom.
        climb_out(120);
        return 0;
    }
    return 1;
}

// #1395: drops every room hazard's live state without laying new ones.
// The Vault Hand's foyer warp (room_apply_foyer_warp) rebuilds the foyer in
// place, a build that skips trap_prepare_room, trap_floor_prepare and
// trap_drift_prepare, where each hazard drops the last room's state; without
// this the room the Hand pulled the hero out of kept ticking in the foyer
// (presses and shears drew into its tilemap, a pendulum held OAM 34..39, a
// swell, wheel, thorn, seal, sentry or lane kept its beat). Call it after the
// build: the generator's scratch shares these bytes. A new hazard adds its
// live state here; scripts/test_foyer_warp_traps.py fails on any trap_*.c
// module it does not know.
void trap_reset_room(void) BANKED {
    u8 n;
    // A live pendulum drew OAM 34..39 above the entity ceiling: park them
    // (pend_retire's way) before the entity pass gets them back.
    if (trap_pend_live)
        for (n = PEND_OAM_LO; n < 40; ++n) shadow_OAM[n].y = 0;
    trap_pend_live = trap_pivot_live = 0;
    entity_oam_top = 40;
    trap_sentry_count = 0;
    trap_sink.x = 0;          // the Rift Sink's seal: its own WRAM byte
    trap_holes.count = 0;     // pit fields' moving cells (#1379): own WRAM
    // The rest live in reach_queue bytes a boss arena owns (spawn_reach.h),
    // as trap_prepare_room knows: a boss room never has these hazards, so
    // never write them there. (The foyer is never a boss room today:
    // run_state_dungeon_entry_cell picks a cell below size - 3.)
    if (procgen_current_room_is_boss) return;
    // Pits, wall spikes, presses, shears, pendulum, pivot and fault lines.
    trap_pit_count = trap_wall_count = 0;
    magma_count = 0;          // swells, and a spike wheel's or thorn's mark
    // Byte 641 is also the Tone Path's inside flag (0/1): drop only the
    // drift lanes' live bit.
    if (drift_state & DRIFT_LIVE) drift_state = 0;
}

u8 trap_room_tick(u8 feet_tile) BANKED {
    // The Riftwild's set-piece fit maps share these scratch bytes and can
    // run after trap_prepare_room (seam streaming), leaving stray counts.
    // Traps never live in the Riftwild, so drop them there.
    if (run_state.world_mode) {
        trap_pit_count = trap_wall_count = 0;
        trap_sentry_count = 0;
        trap_holes.count = 0;
        trap_pend_live = trap_pivot_live = 0;
        entity_oam_top = 40;
        return 0;
    }
    trap_repainted = 0;
    if (trap_wall_count && trap_wall_tick()) return 1;
    if (trap_sentry_count) trap_sentry_tick();
    // At most one VBlank wait a pass across walls and holes.
    if (trap_holes.count) trap_holes_tick(feet_tile, trap_repainted);
    if (feet_tile == BGT_PIT) {
        if (!TRAP_S->fall_grace) return trap_pit_fall();
        player.x = trap_safe_x;
        player.y = trap_safe_y;
    }
    if (TRAP_S->fall_grace) TRAP_S->fall_grace--;
    // The last solid footing: a save climbs back out here. Floor spikes
    // (including a wall trap's) and the moving hole cells (#1379), which
    // may open, never count as a place to land.
    if (feet_tile != BGT_SPIKES
        && (u8)(feet_tile - BGT_CRUMBLE) > (u8)(BGT_HATCH_WARN - BGT_CRUMBLE)) {
        trap_safe_x = player.x;
        trap_safe_y = player.y;
    }
    return 0;
}

void trap_pit_flips(const u8 *tiles, u8 *attrs, u8 line, u8 column) BANKED {
    u8 i, rotate = column ? ROOM_BG_MAP_Y(0) : ROOM_BG_MAP_X(0);
    u8 holes = trap_holes.count;   // plain pit rooms skip the hole test
    // Hardware cell p walked in order through local pointers; its logical
    // index i = (p - rotate) & 31 is worked out only for a matching cell.
    // Indexing the caller's arrays through the banked call's arguments
    // cost ~5000 cycles a line: ~4.5 frames of a court's draw (#1490).
    const u8 *tp = tiles;
    u8 *ap = attrs;
    u8 p, t;
    for (p = 0; p < 32; ++p, ++tp, ++ap) {
        t = *tp;
        if (t == BGT_PIT) {
            i = (u8)((u8)(p - rotate) & 31);
            *ap = column ? TRAP_PIT_ATTR(line, i) : TRAP_PIT_ATTR(i, line);
        }
        // The Rift Sink's seal (trap_sink.c, #1380): four plain tiles.
        else if ((u8)(t - BGT_SINK) < BGT_SINK_COUNT)
            *ap = BGA_SINK;
        else if (holes && t >= BGT_CRUMBLE && t <= BGT_HATCH_WARN) {
            i = (u8)((u8)(p - rotate) & 31);
            *ap = column ? TRAP_HOLE_ATTR(line, i) : TRAP_HOLE_ATTR(i, line);
        }
    }
    // Sentry domes: only inside a dome's own 2x2, so tile 8 anywhere else
    // (a price tag's blank) keeps its own attribute.
    for (i = 0; i < trap_sentry_count; ++i) {
        u8 sx = SENTRY_S->x[i], sy = SENTRY_S->y[i], k;
        // This line's logical index along the dome's other axis.
        u8 lo = column ? sy : sx, at = column ? sx : sy;
        if ((u8)(line - at) > 1) continue;
        for (k = lo; k <= (u8)(lo + 1); ++k) {
            u8 p = (u8)((k + rotate) & 31);
            if (tiles[p] == BGT_SENTRY)
                attrs[p] = column ? SENTRY_ATTR(line, k) : SENTRY_ATTR(k, line);
        }
    }
}

// ---- Shared with the timed floor hazards (trap_magma.c, #1374) -------------

// The same room exclusions and seed as pits and wall traps, so every hazard
// in the family stays out of the same rooms and rebuilds the same way.
u8 trap_room_allowed(void) BANKED {
    return traps_allowed();
}

u8 trap_seed(u8 salt) BANKED {
    return trap_hash(salt);
}

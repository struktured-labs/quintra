#pragma bank 42   // banks 43 and 44 hold the other traps; 42 has the room
// Pivot floors (#1378), the room-trap family's turning hazard: a 4x4
// turnstile section. Its four corners are fixed posts and its 2x2 centre is
// always floor; two opposite sides are closed by solid rails, so the
// section is a two-tile channel, west-east or north-south. On its beat it
// turns a quarter: the rails swap sides and the channel turns with them.
// It lives in one of trap_hazards.c's wall slots (TRAP_KIND_PIVOT), which
// keeps the section's top-left cell in wall_x/y, the channel in bit 2
// (0: west-east, 1: north-south), the phase in bits 0..1 (0 hold, 1 warn)
// and the frame count in wall_timer. trap_hazards.c places it
// (trap_prepare_room) and steps it (trap_wall_tick). The tile helpers below
// are copies of trap_hazards.c's, as in trap_pendulum.c.
//
// Fair by construction: the section sits in an 8x8 box of plain floor, so a
// two-tile walkway always runs round it, clear of doors, the hero's entry
// and the other traps. The turn only changes which way through it is open.
// A hero inside turns with it (an open cell always maps to an open cell);
// a body on it holds the turn, as one under a press does.

#include <gb/gb.h>
#include <gb/cgb.h>

#include "audio/sfx.h"
#include "core/types.h"
#include "game/entity.h"
#include "game/player.h"
#include "game/procgen.h"
#include "game/room.h"
#include "game/run_state.h"
#include "game/trap_hazards.h"
#include "render/pivot_art.h"
#include "render/tiles.h"

#define world_w (TRAP_S->world_w)
#define world_h (TRAP_S->world_h)

static u8 tile_at(u8 x, u8 y) {
    return room_tile_at_px((i16)x << 3, (i16)y << 3);
}

// The tile store read directly, as room_tile_at_wide does for a 31x31
// field (bit 7 is a flag; outside the field is wall). tile_at goes through
// a cross-bank call there, which made each site try cost ~3k cycles.
static u8 raw_at(u8 x, u8 y) {
    if (x >= world_w || y >= world_h) return BGT_WALL;
    if (y < ROOM_H) {
        if (x < ROOM_W) return (u8)(room_tilemap[y][x] & 0x7F);
        return (u8)(room_world_extension[y][x - ROOM_W] & 0x7F);
    }
    return (u8)(room_world_bottom[y - ROOM_H][x] & 0x7F);
}

static void set_raw(u8 x, u8 y, u8 tile) {
    if (y < ROOM_H) {
        if (x < ROOM_W) room_tilemap[y][x] = tile;
        else room_world_extension[y][x - ROOM_W] = tile;
    } else room_world_bottom[y - ROOM_H][x] = tile;
}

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

// The room's door cells, gathered once per placement (on the stack: WRAM
// has no room), the first time a site gets as far as the door test. A
// 14x14 door_near scan for every site that passed its floor box was most
// of a failed placement's cost.
#define DOOR_LIST_MAX 16
typedef struct {
    u8 n;                    // cells listed; 0xFE not gathered, 0xFF too many
    u8 x[DOOR_LIST_MAX], y[DOOR_LIST_MAX];
} door_list_t;

static void door_list_gather(door_list_t *d) {
    u8 x, y, t;
    d->n = 0;
    for (y = 0; y < world_h; ++y)
        for (x = 0; x < world_w; ++x) {
            t = raw_at(x, y);
            if (t != BGT_DOOR && !(t == BGT_PILLAR && (x == 0 || y == 0
                || x == (u8)(world_w - 1) || y == (u8)(world_h - 1)))) continue;
            if (d->n >= DOOR_LIST_MAX) { d->n = 0xFF; return; }
            d->x[d->n] = x;
            d->y[d->n] = y;
            d->n++;
        }
}

// door_near over the listed cells (the same rectangle, the same tiles).
static u8 door_listed_near(door_list_t *d, i8 x0, i8 y0, i8 x1, i8 y1) {
    u8 k;
    if (d->n == 0xFE) door_list_gather(d);
    if (d->n == 0xFF) return door_near(x0, y0, x1, y1);
    for (k = 0; k < d->n; ++k)
        if ((i8)d->x[k] >= x0 && (i8)d->x[k] <= x1
            && (i8)d->y[k] >= y0 && (i8)d->y[k] <= y1) return 1;
    return 0;
}

static u8 law_cell(u8 x, u8 y) {
    if (!procgen_current_room_is_large) return 0;
    return (y >= 3 && y <= 7 && x >= 19)
        || (x >= 24 && x <= 28 && y >= 22);
}

#define PIVOT_HOLD_FRAMES 180   // the channel holds about three seconds
#define PIVOT_WARN_FRAMES  48   // then warns: amber, and a creak when near
#define PIVOT_WAIT_MAX     60   // extra warning frames while a body is on it
#define PIVOT_TRIES       128   // candidate sites tried at room build
#define PIVOT_RAIL_ATTR  (BGPAL_WALL | 0x08)    // bank-1 rail art
#define PIVOT_WARN_ATTR  (BGPAL_CRACK | 0x08)

u8 trap_pivot_live;   // trap_hazards.h

static void load_art(void) {
    VBK_REG = 1;
    set_bkg_data(BGT_PIVOT_RAIL_H, PIVOT_ART_TILES, pivot_art);
    VBK_REG = 0;
}

// Side cell k (0..7) of the section at (x, y): the two middle cells of the
// north, south, west and east sides, in that order. Channel 0 (west-east)
// closes north and south (k 0..3); channel 1 closes west and east (4..7).
static u8 side_x(u8 x, u8 k) {
    return k < 4 ? (u8)(x + 1 + (k & 1)) : (u8)(x + ((k & 2) ? 3 : 0));
}
static u8 side_y(u8 y, u8 k) {
    return k < 4 ? (u8)(y + ((k & 2) ? 3 : 0)) : (u8)(y + 1 + (k & 1));
}

// Paints the eight side cells for channel `ch`; with `warn`, the rails
// glow amber and so do the cells about to close.
static void pivot_paint(u8 i, u8 ch, u8 warn, u8 live) {
    u8 x = trap_wall_x[i], y = trap_wall_y[i], k;
    for (k = 0; k < 8; ++k) {
        u8 closed = (u8)((k < 4) == (ch == 0));
        u8 cx = side_x(x, k), cy = side_y(y, k), tile, attr;
        if (closed) {
            tile = ch ? BGT_PIVOT_RAIL_V : BGT_PIVOT_RAIL_H;
            attr = warn ? PIVOT_WARN_ATTR : PIVOT_RAIL_ATTR;
        } else {
            tile = BGT_FLOOR2;
            attr = warn ? BGPAL_CRACK : BGPAL_FLOOR;
        }
        if (live) put_live(cx, cy, tile, attr);
        else set_raw(cx, cy, tile);
    }
}

// The 4x4 section and a two-tile walkway round it: plain floor, away from
// doors, the hero's arrival, bodies and the other traps.
static u8 pivot_site_ok(u8 x, u8 y, door_list_t *doors) {
    u8 i, j;
    if (x < 3 || y < 3) return 0;
    if ((u8)(x + 6) >= (u8)(world_w - 1) || (u8)(y + 6) >= (u8)(world_h - 1))
        return 0;
    // The cheap tests first: a full room scan runs inside the room build.
    if (near_hero((u8)(x + 2), (u8)(y + 2), 10)) return 0;
    for (i = 0; i < trap_wall_count; ++i) {
        u8 ddx = trap_wall_x[i] > x ? (u8)(trap_wall_x[i] - x)
            : (u8)(x - trap_wall_x[i]);
        u8 ddy = trap_wall_y[i] > y ? (u8)(trap_wall_y[i] - y)
            : (u8)(y - trap_wall_y[i]);
        if ((u8)(ddx + ddy) < 9) return 0;
        // Nor a press plate or a spike apron (up to 2 tiles from its
        // origin) inside the walkway box x-2..x+5.
        if ((u8)(trap_wall_x[i] + 4) >= x && trap_wall_x[i] <= (u8)(x + 7)
            && (u8)(trap_wall_y[i] + 4) >= y && trap_wall_y[i] <= (u8)(y + 7))
            return 0;
    }
    // Six cells (the box's corners and its core) turn most sites away
    // before the full 64-cell scan.
    if (!plain_floor(raw_at((u8)(x - 2), (u8)(y - 2)))
        || !plain_floor(raw_at((u8)(x + 5), (u8)(y + 5)))
        || !plain_floor(raw_at((u8)(x + 5), (u8)(y - 2)))
        || !plain_floor(raw_at((u8)(x - 2), (u8)(y + 5)))
        || !plain_floor(raw_at((u8)(x + 1), (u8)(y + 1)))
        || !plain_floor(raw_at((u8)(x + 2), (u8)(y + 2)))) return 0;
    for (j = (u8)(y - 2); j <= (u8)(y + 5); ++j)
        for (i = (u8)(x - 2); i <= (u8)(x + 5); ++i) {
            if (!plain_floor(raw_at(i, j))) return 0;
            if (law_cell(i, j)) return 0;
        }
    // The entity walk (32 slots) and the door scan last: few sites get here.
    if (body_near((u8)(x - 2), (u8)(y - 2), (u8)(x + 5), (u8)(y + 5))) return 0;
    return !door_listed_near(doors, (i8)(x - 5), (i8)(y - 5), (i8)(x + 8), (i8)(y + 8));
}

void trap_pivot_place(u8 seed) BANKED {
    // Only the interior where a section and its walkway fit: x and y in
    // 3..world-7 (pivot_site_ok's bounds), a 22x22 grid in a 31x31 room.
    u8 span_x = (u8)(world_w - 9), span_y = (u8)(world_h - 9);
    u16 n = (u16)span_x * span_y;
    u16 k, start;
    u8 slot = trap_wall_count, x, y, j, ix, iy;
    door_list_t doors;
    if (slot >= TRAP_WALL_MAX || world_w < 12 || world_h < 12) return;
    start = (u16)((u16)seed * 59u % n);
    doors.n = 0xFE;
    ix = (u8)(start % span_x);
    iy = (u8)(start / span_x);
    // Up to PIVOT_TRIES sites, 13 apart, stepping x and y. The scan runs
    // inside the room build: a whole-room walk (961 cells, each up to a
    // 64-cell floor box) held a build for hundreds of frames when no site
    // fitted, so the cheap tests run first and the walk is capped.
    for (k = 0; k < n && k < PIVOT_TRIES; ++k) {
        if (k) {
            ix = (u8)(ix + 13);
            while (ix >= span_x) { ix = (u8)(ix - span_x); ++iy; }
            if (iy >= span_y) iy = (u8)(iy - span_y);
        }
        x = (u8)(ix + 3);
        y = (u8)(iy + 3);
        if (!pivot_site_ok(x, y, &doors)) continue;
        trap_wall_x[slot] = x;
        trap_wall_y[slot] = y;
        trap_wall_state[slot] = (u8)(TRAP_KIND_PIVOT | ((seed >> 7) << 2));
        // The first turn comes a little sooner than a full hold.
        trap_wall_timer[slot] = (u8)(PIVOT_HOLD_FRAMES / 2);
        trap_wall_count++;
        trap_pivot_live = (u8)(slot + 1);
        for (j = 0; j < 4; ++j) {
            u8 c;
            for (c = 0; c < 4; ++c) set_raw((u8)(x + c), (u8)(y + j), BGT_FLOOR2);
        }
        set_raw(x, y, BGT_PILLAR);
        set_raw((u8)(x + 3), y, BGT_PILLAR);
        set_raw(x, (u8)(y + 3), BGT_PILLAR);
        set_raw((u8)(x + 3), (u8)(y + 3), BGT_PILLAR);
        pivot_paint(slot, (u8)((seed >> 7) & 1), 0, 0);
        load_art();
        return;
    }
}

void trap_set_piece_resume(void) BANKED {
    // A boss room's trap bytes are the Colossus's parts (spawn_reach.h) and
    // trap_prepare_room leaves them alone there: its trap_wall_count is a
    // part coordinate, not a count, so nothing here may walk the slots.
    if (run_state.world_mode || procgen_current_room_is_boss) return;
    if (trap_pivot_live) load_art();
    trap_fault_resume();
}

// Where a hero who cannot turn with the section goes: just outside it, on
// the walkway, the nearest clear spot. 0 when there is none.
static u8 pivot_eject(i16 bx, i16 by) {
    i16 cx[4], cy[4];
    i16 px = (i16)player.x, py = (i16)player.y;
    u16 best = 0xFFFF;
    u8 k, pick = 0xFF;
    cx[0] = bx - 14; cy[0] = py;
    cx[1] = bx + 32; cy[1] = py;
    cx[2] = px;      cy[2] = by - 16;
    cx[3] = px;      cy[3] = by + 32;
    for (k = 0; k < 4; ++k) {
        i16 dx = cx[k] - px, dy = cy[k] - py;
        u16 d = (u16)((dx < 0 ? -dx : dx) + (dy < 0 ? -dy : dy));
        if (d >= best || cx[k] < 0 || cy[k] < 0) continue;
        if (!room_player_position_clear(cx[k], cy[k])) continue;
        best = d;
        pick = k;
    }
    if (pick == 0xFF) return 0;
    player.x = (ppos_t)cx[pick];
    player.y = (ppos_t)cy[pick];
    return 1;
}

// The quarter turn. Returns 0 when it cannot turn yet (a body on the
// section, or a hero with nowhere to go).
static u8 pivot_turn(u8 i) {
    u8 x = trap_wall_x[i], y = trap_wall_y[i];
    u8 ch = (u8)((trap_wall_state[i] >> 2) & 1);
    i16 bx = (i16)x << 3, by = (i16)y << 3;
    i16 px = (i16)player.x, py = (i16)player.y;
    i16 hx = px + 8, hy = py + 10;   // the body's centre
    u8 on;
    if (body_near(x, y, (u8)(x + 3), (u8)(y + 3))) return 0;
    // The feet (x+2..x+13, y+4..y+15, room_step.c) touch the section.
    on = px + 13 >= bx && px + 2 < bx + 32 && py + 15 >= by && py + 4 < by + 32;
    ch ^= 1;
    pivot_paint(i, ch, 0, 1);
    trap_wall_state[i] = (u8)((trap_wall_state[i] & ~0x07) | (ch << 2));
    sfx_play(SFX_HIT);
    room_shake(1, 4);
    if (!on) return 1;
    // A quarter turn clockwise about the centre: (dx, dy) -> (-dy, dx).
    if (hx >= bx && hx < bx + 32 && hy >= by && hy < by + 32) {
        i16 ox = bx + 16, oy = by + 16;
        i16 nx = ox - (hy - oy) - 8, ny = oy + (hx - ox) - 10;
        if (room_player_position_clear(nx, ny)) {
            player.x = (ppos_t)nx;
            player.y = (ppos_t)ny;
            trap_safe_x = player.x;
            trap_safe_y = player.y;
            return 1;
        }
    }
    if (!room_player_position_clear(px, py) && pivot_eject(bx, by)) {
        trap_safe_x = player.x;
        trap_safe_y = player.y;
    }
    return 1;
}

void trap_pivot_tick(u8 i) BANKED {
    u8 state = trap_wall_state[i];
    u8 ch = (u8)((state >> 2) & 1);
    u8 t;
    // A room build without trap_prepare_room (the foyer warp) clears it.
    if (!trap_pivot_live) return;
    t = ++trap_wall_timer[i];
    if (!(state & 1)) {
        if (t < PIVOT_HOLD_FRAMES) return;
        pivot_paint(i, ch, 1, 1);   // amber: the rails and the cells about to close
        if (near_hero((u8)(trap_wall_x[i] + 2), (u8)(trap_wall_y[i] + 2), 14))
            sfx_play(SFX_TICK);
        trap_wall_state[i] = (u8)(state | 1);
        trap_wall_timer[i] = 0;
        return;
    }
    if (t < PIVOT_WARN_FRAMES) return;
    if (!pivot_turn(i)) {
        // Something is on it: keep warning, then give this beat up.
        if (t < (u8)(PIVOT_WARN_FRAMES + PIVOT_WAIT_MAX)) return;
        pivot_paint(i, ch, 0, 1);
    }
    trap_wall_state[i] = (u8)(trap_wall_state[i] & ~3);
    trap_wall_timer[i] = 0;
}

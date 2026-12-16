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
// Fair by construction: the section sits in a box of plain floor, a walkway
// round it clear of doors, the hero's entry and the other traps. The walkway
// is two tiles wide on at least one axis and one tile on the other (#1421):
// 6x8 or 8x6, or the full 8x8. The hero's feet are 12 px wide (x+2..x+13),
// so a one-tile side is never a path; the two-tile sides and the open
// channel are, and test_trap_pivot proves the doors stay connected for a
// 2x2-tile body in both turns, and that a hero the turn shuts out always
// has a clear spot to go.
// The turn only changes which way through it is open.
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
    // A walking pointer: entities[i].field multiplies i by the 28-byte stride
    // for every field, ~0.1 frame a call, and #1421's boxes call this for
    // many more sites.
    u8 i;
    i16 l = (i16)x0 << 3, t = (i16)y0 << 3;
    i16 r = ((i16)x1 << 3) + 8, b = ((i16)y1 << 3) + 8;
    const entity_t *e = entities;
    for (i = 0; i < MAX_ENTITIES; ++i, ++e) {
        i16 ex, ey;
        if (!(e->flags & EF_ACTIVE)) continue;
        if (e->type == ENT_PROJECTILE || e->type == ENT_FX) continue;
        ex = FIX8_TO_INT(e->x);
        ey = FIX8_TO_INT(e->y);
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

// One run of a row's cells, n of them from column x0. The common case, a
// cell that is neither a door nor a pillar, is a single masked compare.
static void door_list_run(door_list_t *d, const u8 *p, u8 n, u8 x0, u8 y) {
    u8 k, t, x;
    for (k = 0; k < n; ++k, ++p) {
        t = (u8)(*p & 0x7F);
        if (t != BGT_DOOR && t != BGT_PILLAR) continue;
        x = (u8)(x0 + k);
        if (t == BGT_PILLAR && x != 0 && y != 0 && x != (u8)(world_w - 1)
            && y != (u8)(world_h - 1)) continue;
        if (d->n >= DOOR_LIST_MAX) { d->n = 0xFF; return; }
        d->x[d->n] = x;
        d->y[d->n] = y;
        d->n++;
    }
}

static void door_list_gather(door_list_t *d) {
    // Each row as one or two plain runs (the tile map's 20 columns, then
    // the extension), so the per-cell work is a read and a compare:
    // through raw_at the gather was ~3.8 frames, half a placement's cost
    // once #1421's boxes sent more sites to the door test.
    u8 y, w = world_w, h = world_h, n;
    d->n = 0;
    for (y = 0; y < h && d->n != 0xFF; ++y) {
        if (y >= ROOM_H) { door_list_run(d, room_world_bottom[y - ROOM_H], w, 0, y); continue; }
        n = w < ROOM_W ? w : ROOM_W;
        door_list_run(d, room_tilemap[y], n, 0, y);
        if (w > ROOM_W && d->n != 0xFF)
            door_list_run(d, room_world_extension[y], (u8)(w - ROOM_W), ROOM_W, y);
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

#define PIVOT_HOLD_FRAMES 180   // the channel holds about three seconds
#define PIVOT_WARN_FRAMES  48   // then warns: amber, and a creak when near
#define PIVOT_WAIT_MAX     60   // extra warning frames while a body is on it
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

// A wall, pillar or crystal: the hard scenery a one-tile slit runs between
// (test_stage_archetypes' false one-tile gaps).
static u8 hard_at(u8 x, u8 y) {
    u8 t = raw_at(x, y);
    return t == BGT_WALL || t == BGT_PILLAR || t == BGT_CRYSTAL;
}

// The 4x4 section and its walkway (wx tiles left and right, wy above and
// below; one of them 2, the other 1 or 2): plain floor, away from doors, the
// hero's arrival, bodies and the other traps. trap_pivot_place's sweep has
// already proved the floor box x-wx..x+3+wx, y-wy..y+3+wy (no law cells) of
// every site it asks about, so only the bounds and the rest are tested here.
static u8 pivot_site_ok(u8 x, u8 y, u8 wx, u8 wy, door_list_t *doors) {
    u8 i, x0, y0, x1, y1;
    if (x <= wx || y <= wy) return 0;
    x0 = (u8)(x - wx);
    y0 = (u8)(y - wy);
    x1 = (u8)(x + 3 + wx);
    y1 = (u8)(y + 3 + wy);
    if ((u8)(x1 + 1) >= (u8)(world_w - 1) || (u8)(y1 + 1) >= (u8)(world_h - 1))
        return 0;
    // A one-tile side's cell beside a corner post is a slit if hard scenery
    // stands just beyond it: a gap the 12 px feet can't use that reads as a
    // route. 6 of 130 census rooms lose their sites to this.
    if (wx == 1 && (hard_at((u8)(x - 2), y) || hard_at((u8)(x - 2), (u8)(y + 3))
        || hard_at((u8)(x + 5), y) || hard_at((u8)(x + 5), (u8)(y + 3)))) return 0;
    if (wy == 1 && (hard_at(x, (u8)(y - 2)) || hard_at((u8)(x + 3), (u8)(y - 2))
        || hard_at(x, (u8)(y + 5)) || hard_at((u8)(x + 3), (u8)(y + 5)))) return 0;
    if (near_hero((u8)(x + 2), (u8)(y + 2), 10)) return 0;
    for (i = 0; i < trap_wall_count; ++i) {
        u8 ddx = trap_wall_x[i] > x ? (u8)(trap_wall_x[i] - x)
            : (u8)(x - trap_wall_x[i]);
        u8 ddy = trap_wall_y[i] > y ? (u8)(trap_wall_y[i] - y)
            : (u8)(y - trap_wall_y[i]);
        if ((u8)(ddx + ddy) < 9) return 0;
        // Nor a press plate or a spike apron (up to 2 tiles from its
        // origin) inside the walkway box.
        if ((u8)(trap_wall_x[i] + 2) >= x0 && trap_wall_x[i] <= (u8)(x1 + 2)
            && (u8)(trap_wall_y[i] + 2) >= y0 && trap_wall_y[i] <= (u8)(y1 + 2))
            return 0;
    }
    // No door within three tiles of the box (a short list, gathered the
    // first time a site gets this far), then no body on it.
    if (door_listed_near(doors, (i8)(x0 - 3), (i8)(y0 - 3), (i8)(x1 + 3), (i8)(y1 + 3)))
        return 0;
    return !body_near(x0, y0, x1, y1);
}

void trap_pivot_place(u8 seed) BANKED {
    // #1416: one pass over the room finds every site whose floor box is plain
    // floor with no law cell. run counts the clear cells ending at column i
    // of this row. #1421: two boxes, so the walkway is two tiles on one axis
    // and one on the other:
    //   tall, 6x8 (x-1..x+4, y-2..y+5): col6[i] counts the rows in a row, up
    //     to 8, whose run at i reached 6; at 8 the site is (i - 4, j - 5);
    //   wide, 8x6 (x-2..x+5, y-1..y+4): col8[i] counts the rows whose run
    //     reached 8, up to 6; at 6 the site is (i - 5, j - 4).
    // About 961 tile reads, one each. Of the sites that pass the rest of the
    // rule, the one with the lowest seeded key is used, so the section still
    // moves with the seed.

    u8 slot = trap_wall_count, x, y, j, i, run, t, key, best = 0;
    u8 ki, kj;   // i * 37 and j * 101 in u8, kept by adding (#1421)
    u8 w = world_w, law_lo, law_hi;
    u8 col6[ROOM_WIDE_W_TILES], col8[ROOM_WIDE_W_TILES], *c6, *c8;
    u8 bx = 0, by = 0, found = 0, large = procgen_current_room_is_large;
    const u8 *row, *ext, *p;
    door_list_t doors;
    if (slot >= TRAP_WALL_MAX || world_w < 12 || world_h < 12
        || world_w > ROOM_WIDE_W_TILES) return;
    doors.n = 0xFE;
    for (i = 0; i < w; ++i) col6[i] = col8[i] = 0;
    // A site's key is (u8)(x * 37) ^ (u8)(y * 101) ^ seed. #1421's boxes ask
    // it of several hundred cells a room, and a multiply is SDCC's 16-bit
    // helper call, so both products are kept by adding instead.
    kj = 0;
    for (j = 0; j < world_h; ++j, kj += 101) {
        if (j < ROOM_H) { row = room_tilemap[j]; ext = room_world_extension[j]; }
        else { row = room_world_bottom[j - ROOM_H]; ext = row + ROOM_W; }
        // This row's law cells (trap_hazards.c's law_cell), as a column
        // range: x >= 19 in rows 3-7, x 24-28 from row 22, of a large room.
        law_lo = 0xFF;
        law_hi = 0xFF;
        if (large) {
            if (j >= 3 && j <= 7) law_lo = 19;
            else if (j >= 22) { law_lo = 24; law_hi = 28; }
        }
        run = 0;
        ki = 0;
        // Walking pointers, not row[i] / col6[i]: the sweep reads every cell,
        // and SDCC indexes through the stack each time.
        p = row;
        c6 = col6;
        c8 = col8;
        for (i = 0; i < w; ++i, ki += 37, ++p, ++c6, ++c8) {
            if (i == ROOM_W) p = ext;
            t = (u8)(*p & 0x7F);
            // Plain floor, and not a law cell.
            if ((t == BGT_FLOOR || t == BGT_FLOOR2 || t == BGT_FLOOR3)
                && !(i >= law_lo && i <= law_hi)) {
                if (run < 8) ++run;
            } else run = 0;
            if (run < 6) { *c6 = 0; *c8 = 0; continue; }
            if (*c6 < 8) ++*c6;
            if (run < 8) *c8 = 0;
            else if (*c8 < 6) ++*c8;
            if (*c6 == 8) {               // tall box: one tile left and right
                x = (u8)(i - 4);
                y = (u8)(j - 5);
                key = (u8)((u8)(ki - 148) ^ (u8)(kj - 505) ^ seed);  // x*37, y*101
                if ((!found || key < best) && pivot_site_ok(x, y, 1, 2, &doors)) {
                    found = 1;
                    best = key;
                    bx = x;
                    by = y;
                }
            }
            if (*c8 == 6) {               // wide box: one tile above and below
                x = (u8)(i - 5);
                y = (u8)(j - 4);
                key = (u8)((u8)(ki - 185) ^ (u8)(kj - 404) ^ seed);
                if ((!found || key < best) && pivot_site_ok(x, y, 2, 1, &doors)) {
                    found = 1;
                    best = key;
                    bx = x;
                    by = y;
                }
            }
        }
    }
    if (!found) return;
    x = bx;
    y = by;
    trap_wall_x[slot] = x;
    trap_wall_y[slot] = y;
    trap_wall_state[slot] = (u8)(TRAP_KIND_PIVOT | ((seed >> 7) << 2));
    // The first turn comes a little sooner than a full hold.
    trap_wall_timer[slot] = (u8)(PIVOT_HOLD_FRAMES / 2);
    trap_wall_count++;
    trap_pivot_live = (u8)(slot + 1);
    for (j = 0; j < 4; ++j)
        for (i = 0; i < 4; ++i) set_raw((u8)(x + i), (u8)(y + j), BGT_FLOOR2);
    set_raw(x, y, BGT_PILLAR);
    set_raw((u8)(x + 3), y, BGT_PILLAR);
    set_raw(x, (u8)(y + 3), BGT_PILLAR);
    set_raw((u8)(x + 3), (u8)(y + 3), BGT_PILLAR);
    pivot_paint(slot, (u8)((seed >> 7) & 1), 0, 0);
    load_art();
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

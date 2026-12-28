#pragma bank 47   // its own bank: 44 holds trap_hazards.c (and, on other
                  // stacks, magma and the wheels), 45 was the guardians'
// Floors with holes (#1379). From Ember Depths on, a pit room lays some of
// its pits as fields: 2-4 of #1152's 2x2 pit cells joined as a 4x2 or 2x4
// band, an L (Toxic Mire on) or a 4x4 block (Golden Temple on). From Toxic
// Mire some field cells move:
//   crumble  loose floor. The hero's feet crack it (a crack and the cracking
//            art); CRUMBLE_CRACK_PASSES later it falls away into a pit, and
//            CRUMBLE_OPEN_PASSES after that it re-forms once nobody is on it.
//   hatch    a trapdoor panel on a beat: shut, then the warning (hatch_warn
//            art and a tick) for HATCH_WARN_PASSES, then open.
// An open cell is a plain BGT_PIT: trap_room_tick's fall rules apply, so
// Corvin and the Rift Hook cross, Easy loses a heart, and Phoenix answers.
//
// Fair by construction: a whole field needs #1152's ring of plain floor
// round its bounding box (two tiles), so a two-tile lane always runs past
// it, open cells and all, and it keeps four tiles from every door, six from
// where the hero arrives, and off the door-to-door cross. A cell never
// opens under an enemy or a pickup (it waits), a crumble cell never
// re-forms under the hero, and no moving cell counts as solid footing to
// climb back out onto (trap_room_tick).
//
// No fields, crumble or hatches in the Frost Vault, the post-win descent's
// included (the stage theme is bosses_beaten % N_STAGES).

#include <gb/gb.h>
#include <gb/cgb.h>

#include "audio/sfx.h"
#include "core/types.h"
#include "game/entity.h"
#include "game/player.h"
#include "game/procgen.h"
#include "game/room.h"
#include "game/run_state.h"
#include "game/status.h"
#include "game/trap_hazards.h"
#include "game/trap_holes.h"
#include "render/hole_art.h"
#include "render/tiles.h"
#include "stages.h"

trap_holes_t trap_holes;

#define FROST_STAGE 3   // Frost Vault's stage index (content/src/stages.rs)

#define holes_w ((u8)(room_world_width >> 3))
#define holes_h ((u8)(room_world_height >> 3))

static u8 tile_at(u8 x, u8 y) {
    return room_tile_at_px((i16)x << 3, (i16)y << 3);
}

static u8 plain_floor(u8 t) {
    return t == BGT_FLOOR || t == BGT_FLOOR2 || t == BGT_FLOOR3;
}

// Ambient Law architecture rewrites these cells when its altar turns.
static u8 law_cell(u8 x, u8 y) {
    return (y >= 3 && y <= 7 && x >= 19) || (x >= 24 && x <= 28 && y >= 22);
}

// trap_prepare_room's floor map (trap_hazards.h, #1438), live while the
// fields are placed: the rings test a row of it at a time.
static const u8 bit8[8] = { 0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80 };
// bits_from[k]: bits k..7 of a map byte (k = 8: none).
static const u8 bits_from[9] = {
    0xFF, 0xFE, 0xFC, 0xF8, 0xF0, 0xE0, 0xC0, 0x80, 0x00
};

// Every tile of x0..x1, y0..y1 is plain floor off the Law cells.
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

static void set_raw(u8 x, u8 y, u8 tile) {
    if (y < ROOM_H) {
        if (x < ROOM_W) room_tilemap[y][x] = tile;
        else room_world_extension[y][x - ROOM_W] = tile;
    } else room_world_bottom[y - ROOM_H][x] = tile;
}

// A placement write: set_raw, and the floor map kept in step for the
// placers after this one. The beat's repaint (paint) stays plain set_raw.
static void set_placed(u8 x, u8 y, u8 tile) {
    set_raw(x, y, tile);
    if (trap_floor_bits_live && trap_floor_row_built[y]) {
        u8 *b = (TRAP_FLOOR_BITS_ROW(y) + (x >> 3));
        if (plain_floor(tile)
            && !(procgen_current_room_is_large && law_cell(x, y)))
            *b |= bit8[x & 7];
        else *b &= (u8)~bit8[x & 7];
    }
}

// The fields' strided walk: c = (start + k * step) % n split into
// (c % cols, c / cols), stepped without a division a candidate (#1438).
static u16 walk_c, walk_n;
static u8 walk_x, walk_y, walk_cols, walk_step;

static void walk_split(void) {
    walk_x = (u8)(walk_c % walk_cols);
    walk_y = (u8)(walk_c / walk_cols);
}

static void walk_next(void) {
    walk_c += walk_step;
    if (walk_c >= walk_n) {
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

static u8 door_near(i8 x0, i8 y0, i8 x1, i8 y1) {
    i8 x, y;
    if (x0 < 0) x0 = 0;
    if (y0 < 0) y0 = 0;
    if (x1 >= (i8)holes_w) x1 = (i8)(holes_w - 1);
    if (y1 >= (i8)holes_h) y1 = (i8)(holes_h - 1);
    for (y = y0; y <= y1; ++y)
        for (x = x0; x <= x1; ++x) {
            u8 t = tile_at((u8)x, (u8)y);
            if (t == BGT_DOOR) return 1;
            if (t == BGT_PILLAR && (x == 0 || y == 0
                || x == (i8)(holes_w - 1) || y == (i8)(holes_h - 1))) return 1;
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

// ---- Fields ------------------------------------------------------------------

// Shapes as a mask of 2x2 cells: bit 0 top-left, 1 top-right, 2 bottom-left,
// 3 bottom-right. Two-cell bands, then the four Ls, then the block.
static const u8 shape_mask[7] = { 0x3, 0x5, 0x7, 0xB, 0xD, 0xE, 0xF };

// A field whose bounding box is x..x+w-1, y..y+h-1 needs a two-tile ring of
// plain floor round the box, no tile on the cross lanes (columns 9-10,
// rows 8-9) or the Law cells, no body within a tile, no door within four
// tiles and the hero's arrival more than six tiles from the box. The cheap
// tests run first: this runs on room entry, seam streams included.
static u8 field_site_ok(u8 x, u8 y, u8 w, u8 h) {
    u8 hx, hy;
    u8 x1 = (u8)(x + w - 1), y1 = (u8)(y + h - 1);
    if ((u8)(x1 + 5) > holes_w || (u8)(y1 + 5) > holes_h) return 0;
    if (x <= 10 && x1 >= 9) return 0;
    if (y <= 9 && y1 >= 8) return 0;
    hx = (u8)((player.x + 8) >> 3);
    hy = (u8)((player.y + 12) >> 3);
    if ((u8)(hx + 6) >= x && hx <= (u8)(x1 + 6)
        && (u8)(hy + 6) >= y && hy <= (u8)(y1 + 6)) return 0;
    if (!floor_box_ok((u8)(x - 2), (u8)(y - 2), (u8)(x1 + 2), (u8)(y1 + 2)))
        return 0;
    if (body_near((u8)(x - 1), (u8)(y - 1), (u8)(x1 + 1), (u8)(y1 + 1)))
        return 0;
    return !door_near((i8)(x - 4), (i8)(y - 4), (i8)(x1 + 4), (i8)(y1 + 4));
}

static void set_cell(u8 x, u8 y, u8 tile) {
    set_placed(x, y, tile);
    set_placed((u8)(x + 1), y, tile);
    set_placed(x, (u8)(y + 1), tile);
    set_placed((u8)(x + 1), (u8)(y + 1), tile);
}

// The field's moving cells: one in Toxic Mire and Shadow Keep, up to two
// from Golden Temple, each crumble or hatch by the seed.
static void add_moving(u8 x, u8 y, u8 mask, u8 stage, u8 seed) {
    u8 want = (u8)(1 + (stage >= 6 && (seed & 0x40))), c, n = 0;
    u8 start = (u8)(seed & 3);
    for (c = 0; c < 4 && n < want && trap_holes.count < HOLE_MAX; ++c) {
        u8 q = (u8)((start + c) & 3);
        u8 cx, cy, k, kind;
        if (!(mask & (u8)(1 << q))) continue;
        // A two-cell band keeps one pit, so it still reads as a hole.
        if (mask == 0x3 || mask == 0x5) want = 1;
        cx = (u8)(x + ((q & 1) << 1));
        cy = (u8)(y + ((q & 2)));
        kind = (u8)(((seed >> (2 + n)) & 1) ? HOLE_HATCH : HOLE_CRUMBLE);
        k = trap_holes.count;
        trap_holes.cell[k] = (u8)((cx >> 1) | ((cy >> 1) << 4));
        trap_holes.state[k] = (u8)(kind << 4 | HOLE_SHUT);
        // Hatches start their beats apart, the first a second in.
        trap_holes.timer[k] = (u8)(60 + k * 45);
        set_cell(cx, cy, kind == HOLE_HATCH ? BGT_HATCH : BGT_CRUMBLE);
        trap_holes.count++;
        n++;
    }
}

// One field of shape `shape` on the first site that fits, walking the even
// grid from `seed` with a prime stride (every candidate once). Lays its pit
// cells and returns 1, or returns 0 when nothing fits.
static u8 place_field(u8 shape, u16 seed, u8 stage, u8 cell_seed) {
    u8 mask = shape_mask[shape];
    u8 w = (mask & 0xA) ? 4 : 2, h = (mask & 0xC) ? 4 : 2, q;
    u8 cols = (u8)((holes_w - 10) >> 1), rows = (u8)((holes_h - 10) >> 1);
    u16 n = (u16)cols * rows, k, start = (u16)(seed % n);
    u8 step = (n % 7u) ? 7 : (n % 11u) ? 11 : 1;
    walk_c = start;
    walk_n = n;
    walk_cols = cols;
    walk_step = step;
    walk_split();
    for (k = 0; k < n; ++k, walk_next()) {
        u8 x = (u8)(4 + (walk_x << 1));
        u8 y = (u8)(4 + (walk_y << 1));
        if (!field_site_ok(x, y, w, h)) continue;
        for (q = 0; q < 4; ++q)
            if (mask & (u8)(1 << q))
                set_cell((u8)(x + ((q & 1) << 1)), (u8)(y + (q & 2)), BGT_PIT);
        if (stage >= 4) add_moving(x, y, mask, stage, cell_seed);
        return 1;
    }
    return 0;
}

void trap_holes_place(u8 stage, u8 want, u8 field_seed, u8 cell_seed) BANKED {
    u8 f, shapes;
    trap_holes.count = 0;
    if ((u8)(run_state.bosses_beaten % N_STAGES) == FROST_STAGE) return;
    if (holes_w < 16 || holes_h < 16) return;
    // Bands in Ember Depths, Ls from Toxic Mire, the block from Golden Temple.
    shapes = stage >= 6 ? 7 : stage >= 4 ? 6 : 2;
    for (f = 0; f < want; ++f) {
        // The roll fixed field_seed's low nibble (trap_prepare_room): take
        // the shape from the high one, or Ember would only ever get one band.
        u8 shape = (u8)((u8)(field_seed >> 4) + f * 3) % shapes;
        u16 seed = (u16)field_seed * 13u + f * 101u;
        u8 cs = (u8)(cell_seed + f * 0x55);
        // A shape that fits nowhere falls back to a band.
        if (!place_field(shape, seed, stage, cs)
            && (shape < 2 || !place_field((u8)(shape & 1), seed, stage, cs)))
            continue;
        trap_pit_count++;
    }
    if (trap_holes.count) {
        VBK_REG = 1;
        set_bkg_data(BGT_CRUMBLE, 4, hole_art_tiles);
        VBK_REG = 0;
    }
}

// ---- The beat ----------------------------------------------------------------

static u8 cell_x(u8 i) { return (u8)((trap_holes.cell[i] & 0x0F) << 1); }
static u8 cell_y(u8 i) { return (u8)((trap_holes.cell[i] >> 4) << 1); }

static void paint(u8 i) {
    u8 x = cell_x(i), y = cell_y(i), a, b;
    u8 phase = trap_holes.state[i] & 0x0F;
    u8 hatch = (u8)(trap_holes.state[i] >> 4) == HOLE_HATCH;
    u8 tile = phase == HOLE_OPEN ? BGT_PIT
        : hatch ? (phase == HOLE_WARN ? BGT_HATCH_WARN : BGT_HATCH)
        : (phase == HOLE_WARN ? BGT_CRACKING : BGT_CRUMBLE);
    // The map first: an open quarter's edges depend on its neighbours.
    for (b = 0; b < 2; ++b)
        for (a = 0; a < 2; ++a) set_raw((u8)(x + a), (u8)(y + b), tile);
    // All four quarters in one VBlank.
    wait_vbl_done();
    for (b = 0; b < 2; ++b)
        for (a = 0; a < 2; ++a) {
            u8 tx = (u8)(x + a), ty = (u8)(y + b);
            u8 attr = TRAP_HOLE_ATTR(tx, ty), show = tile;
            if (phase == HOLE_OPEN) show = trap_pit_look(tx, ty, &attr);
            VBK_REG = 0;
            set_bkg_tiles(ROOM_BG_MAP_X(tx), ROOM_BG_MAP_Y(ty), 1, 1, &show);
            VBK_REG = 1;
            set_bkg_tiles(ROOM_BG_MAP_X(tx), ROOM_BG_MAP_Y(ty), 1, 1, &attr);
        }
    VBK_REG = 0;
    trap_pit_ring(x, y);
}

static u8 hero_on(u8 i) {
    u8 fx = (u8)((player.x + 8) >> 3), fy = (u8)((player.y + 12) >> 3);
    return (u8)((fx >> 1) | ((fy >> 1) << 4)) == trap_holes.cell[i];
}

// An enemy, pickup or fixture on the cell: it waits to open.
static u8 body_on(u8 i) {
    u8 x = cell_x(i), y = cell_y(i);
    return body_near(x, y, (u8)(x + 1), (u8)(y + 1));
}

void trap_holes_tick(u8 feet_tile, u8 painted) BANKED {
    u8 i;
    // The feet on intact crumble crack it at once.
    if (feet_tile == BGT_CRUMBLE) {
        for (i = 0; i < trap_holes.count; ++i) {
            if (trap_holes.state[i] != (u8)(HOLE_CRUMBLE << 4 | HOLE_SHUT)
                || !hero_on(i)) continue;
            trap_holes.state[i] = (u8)(HOLE_CRUMBLE << 4 | HOLE_WARN);
            // The beat below steps this cell in this same pass too.
            trap_holes.timer[i] = CRUMBLE_CRACK_PASSES + 1;
            paint(i);
            painted = 1;
            sfx_play(SFX_HIT);
            break;
        }
    }
    for (i = 0; i < trap_holes.count; ++i) {
        u8 kind = (u8)(trap_holes.state[i] >> 4);
        u8 phase = (u8)(trap_holes.state[i] & 0x0F);
        // Intact crumble waits for the hero's feet.
        if (kind == HOLE_CRUMBLE && phase == HOLE_SHUT) continue;
        if (trap_holes.timer[i] > 1) { trap_holes.timer[i]--; continue; }
        // One repaint a pass; the rest wait a pass (their timers stay 1).
        if (painted) continue;
        // Never open under a body, nor under a hero who cannot move (Stop):
        // the warning is only fair to a hero who can step off.
        if (phase == HOLE_WARN && (body_on(i)
            || (player_status_kind == QSTATUS_STOP && hero_on(i)))) {
            trap_holes.timer[i] = HOLE_WAIT_PASSES;
            continue;
        }
        if (kind == HOLE_CRUMBLE) {
            if (phase == HOLE_WARN) {
                phase = HOLE_OPEN;
                trap_holes.timer[i] = CRUMBLE_OPEN_PASSES;
            } else {
                // Re-form only with nobody on it (a hero crossing it).
                if (hero_on(i)) { trap_holes.timer[i] = HOLE_WAIT_PASSES; continue; }
                phase = HOLE_SHUT;
            }
        } else {
            phase = phase == HOLE_OPEN ? HOLE_SHUT : (u8)(phase + 1);
            trap_holes.timer[i] = phase == HOLE_SHUT ? HATCH_SHUT_PASSES
                : phase == HOLE_WARN ? HATCH_WARN_PASSES : HATCH_OPEN_PASSES;
            if (phase == HOLE_WARN) sfx_play(SFX_TICK);
        }
        trap_holes.state[i] = (u8)(kind << 4 | phase);
        paint(i);
        painted = 1;
    }
}

// ---- The hero beside a hole (called from trap_hazards.c) ----------------
// Monsters keep off every pit through trap_magma.c's floor-hazard helpers
// (#1415), which cover BGT_PIT with the magma tiles.

// room_stumble_off_hazard's four-way step, which also refuses a moving hole
// cell (#1379, it may open). For trap_hazards.c's climb_out; kept out of
// room_collision.c (bank 35) and trap_hazards.c, both near full.
void trap_holes_stumble_off(void) BANKED {
    static const i8 dx[4] = { 0, 8, 0, -8 };
    static const i8 dy[4] = { -8, 0, 8, 0 };
    u8 i;
    for (i = 0; i < 4; ++i) {
        ppos_t nx = (ppos_t)(player.x + dx[i]);
        ppos_t ny = (ppos_t)(player.y + dy[i]);
        u8 t = room_tile_at_px(nx + 8, ny + 12);
        if (t == BGT_SPIKES || t == BGT_VOID || t == BGT_PIT
            || (u8)(t - BGT_CRUMBLE) <= (u8)(BGT_HATCH_WARN - BGT_CRUMBLE))
            continue;
        if (room_player_push_clear(nx, ny)) {
            player.x = nx;
            player.y = ny;
            return;
        }
    }
}

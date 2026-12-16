#pragma bank 50   // own bank: 46 (with the Rift Sink and the Hexa sanctum art) overflowed once the hazard trunks met (#1371)
// Drift lanes (#1381). A lane is a band of chevron floor, two tiles wide and
// six to ten long, running across the room or down it. Anything whose feet
// centre is on a lane, the hero or a walking enemy, is nudged along it one
// pixel every other pass (about half walking pace), with the step's own
// collision, so a wall or a pillar stops the carry. You can walk against
// it, cross it, or ride it, and a dodge-dash breaks straight out.
//
// The beat: all of a room's lanes run one way for about five seconds, then
// flip. For the last second before a flip the chevrons flash, alternating
// with a bright arrow that points the coming way, and a tick sounds.
//
// Lanes are authored after the room's terrain, pits, wall spikes and magma
// from the run seed and the dungeon cell (trap_seed with its own salts,
// TRAP_SALT_DRIFT_*), so a revisit or a Continue rebuilds the same lanes
// without touching procgen's RNG stream (the C/Rust parity check). They
// live in the tilemap as BGT_DRIFT_H / BGT_DRIFT_V, which every walker
// already treats as floor (render/tiles.h); the state is one byte.
//
// Fair by placement: a lane lies on plain floor with a ring of floor or
// solid scenery (which stops the carry like a wall), four tiles from
// every door and from where the hero arrives, never starts under an enemy,
// never lies along the door-to-door cross lanes (it may cross them), and
// keeps three tiles (four past either end, both of which lead downstream on
// some beat) from pits, spikes, wall launchers, Rift Sink seals, magma
// swells, every wall slot (wall spikes, crusher presses, door shears, a
// pendulum, a pivot floor) and every Glare Sentry dome, so the carry always
// ends on safe ground, or against scenery that stops it, with room to react.

#include <gb/gb.h>
#include <gb/cgb.h>

#include "audio/sfx.h"
#include "core/types.h"
#include "game/enemy_ai.h"
#include "game/entity.h"
#include "game/kite_room.h"
#include "game/loop.h"
#include "game/player.h"
#include "game/procgen.h"
#include "game/rime_room.h"
#include "game/room.h"
#include "game/run_state.h"
#include "game/trap_drift.h"
#include "game/trap_hazards.h"
#include "game/trap_magma.h"
#include "game/trap_sentry.h"
#include "render/tiles.h"

#include "game/trap_drift_art.h"

#define DRIFT_ART_RIGHT 0
#define DRIFT_ART_LEFT  1
#define DRIFT_ART_DOWN  2
#define DRIFT_ART_UP    3

// The hero's step test (room.c, bank 1), as wolfkin_max.c declares it.
u8 room_step_ok(i16 x, i16 y) BANKED;

// ---- Tile access (the same streamed-room layout trap_magma.c uses) ---------

#define drift_w ((u8)(room_world_width >> 3))
#define drift_h ((u8)(room_world_height >> 3))

// The tile at (x,y), read straight from the three arrays (inside the world:
// every caller is). Placement reads hundreds of tiles in a room build, and
// room_tile_at_px's pixel round trip cost most of it.
static u8 tile_at(u8 x, u8 y) {
    if (y < ROOM_H)
        return x < ROOM_W ? room_tilemap[y][x]
                          : room_world_extension[y][(u8)(x - ROOM_W)];
    return room_world_bottom[(u8)(y - ROOM_H)][x];
}

static void set_raw(u8 x, u8 y, u8 tile) {
    if (y < ROOM_H) {
        if (x < ROOM_W) room_tilemap[y][x] = tile;
        else room_world_extension[y][x - ROOM_W] = tile;
    } else room_world_bottom[y - ROOM_H][x] = tile;
}

// Macros, not functions: SDCC calls even a one-line static, and placement
// tests these thousands of times. Floor variants and the scenery after
// them are one run of ids (checked below).
#if BGT_FLOOR3 != BGT_FLOOR2 + 1 || BGT_PILLAR != BGT_FLOOR2 + 2 \
    || BGT_CRYSTAL != BGT_FLOOR2 + 3 || BGT_RUBBLE != BGT_FLOOR2 + 4
#error "drift lanes expect FLOOR2, FLOOR3, PILLAR, CRYSTAL, RUBBLE in a row"
#endif
#define PLAIN_FLOOR(t) ((t) == BGT_FLOOR || (u8)((t) - BGT_FLOOR2) <= 1)
// What may border a lane: floor, or scenery that simply stops the carry
// (a wall, a pillar, a crystal, rubble). Never a door, a hazard or a
// puzzle fixture.
#define RING_OK(t) ((t) == BGT_FLOOR || (t) == BGT_WALL \
    || (u8)((t) - BGT_FLOOR2) <= 4)

// ---- Art -------------------------------------------------------------------

// Both chevrons into VRAM bank 1, scrolled `o` pixels the way they point.
// The art is rebuilt every other pass, so anything that overwrote the tiles
// (a resume, a vignette, the Compass) heals at once. `flash` draws the
// bright arrow pointing the coming way instead (the warning).
static void drift_upload(u8 o, u8 neg, u8 flash) {
    u8 buf[32];
    const u8 *h, *v;
    u8 i, b;
    if (flash) neg = (u8)!neg;
    h = (flash ? drift_flash_art : drift_art)[neg ? DRIFT_ART_LEFT : DRIFT_ART_RIGHT];
    v = (flash ? drift_flash_art : drift_art)[neg ? DRIFT_ART_UP : DRIFT_ART_DOWN];
    for (i = 0; i < 16; ++i) {
        // Rightward art moves right (a rotate right), leftward moves left.
        b = h[i];
        buf[i] = neg ? (u8)((u8)(b << o) | (u8)(b >> (u8)(8 - o)))
                     : (u8)((u8)(b >> o) | (u8)(b << (u8)(8 - o)));
    }
    for (i = 0; i < 8; ++i) {
        // Row r shows the art's row r - o going down, r + o going up.
        u8 src = (u8)((neg ? (u8)(i + o) : (u8)(i - o)) & 7);
        buf[16 + (i << 1)] = v[src << 1];
        buf[17 + (i << 1)] = v[(src << 1) + 1];
    }
    VBK_REG = 1;
    set_bkg_data(BGT_DRIFT_H, 2, buf);
    VBK_REG = 0;
}

// ---- Placement -------------------------------------------------------------

// Ambient Law architecture rewrites these cells when its altar turns
// (the same cells trap_hazards.c keeps pits off).
#define LAW_CELL(x, y) (((u8)((y) - 3) <= 4 && (x) >= 19) \
    || ((u8)((x) - 24) <= 4 && (y) >= 22))

// Tiles that hurt or swallow: a pit, magma glow and lava (4..6), floor
// spikes, a wall launcher, a Rift Sink's seal (trap_sink.c, #1380), so no
// lane delivers the hero into its pull.
static u8 hazard_tile(u8 t) {
    return (u8)(t - BGT_MAGMA_GLOW) <= (u8)(BGT_MAGMA_MOLTEN - BGT_MAGMA_GLOW)
        || t == BGT_SPIKES || t == BGT_ARROW_TRAP
        || (u8)(t - BGT_SINK) < BGT_SINK_COUNT;
}

// Any door (or a pillar standing in a doorway) in tiles x0..x1, y0..y1.
// Any hazard tile there too, when `hazards`. Coordinates are clamped.
static u8 box_has(i8 x0, i8 y0, i8 x1, i8 y1, u8 hazards) {
    i8 x, y;
    if (x0 < 0) x0 = 0;
    if (y0 < 0) y0 = 0;
    if (x1 >= (i8)drift_w) x1 = (i8)(drift_w - 1);
    if (y1 >= (i8)drift_h) y1 = (i8)(drift_h - 1);
    for (y = y0; y <= y1; ++y)
        for (x = x0; x <= x1; ++x) {
            u8 t = tile_at((u8)x, (u8)y);
            if (hazards) {
                if (hazard_tile(t)) return 1;
                continue;
            }
            if (t == BGT_DOOR) return 1;
            if (t == BGT_PILLAR && (x == 0 || y == 0
                || x == (i8)(drift_w - 1) || y == (i8)(drift_h - 1))) return 1;
        }
    return 0;
}

// Doors (and doorway pillars) stand only on the room's outer edge, so a
// door within four tiles of x0..x1, y0..y1 is found on the edge rows and
// columns that the four-tile box reaches, not by scanning the whole box.
static u8 door_near(u8 x0, u8 y0, u8 x1, u8 y1) {
    i8 bx0 = (i8)(x0 - 4), by0 = (i8)(y0 - 4);
    i8 bx1 = (i8)(x1 + 4), by1 = (i8)(y1 + 4);
    i8 ex = (i8)(drift_w - 1), ey = (i8)(drift_h - 1);
    if (bx0 <= 0 && box_has(0, by0, 0, by1, 0)) return 1;
    if (bx1 >= ex && box_has(ex, by0, ex, by1, 0)) return 1;
    if (by0 <= 0 && box_has(bx0, 0, bx1, 0, 0)) return 1;
    if (by1 >= ey && box_has(bx0, ey, bx1, ey, 0)) return 1;
    return 0;
}

// A magma swell's crust is the stage's own cracked floor, so the swells are
// checked by their rectangles, not their tiles. magma_count doubles as the
// room's mark: WHEEL_MARK / THORN_MARK say a spike wheel or a thorn bloom
// holds the scratch instead, and its sweep (2x2 centre plus reach) is the
// rectangle. Read as a count, either mark walked 128 phantom swells and
// turned every lane down (#1407).
static u8 magma_near(u8 x0, u8 y0, u8 x1, u8 y1) {
    u8 k, cx, cy, r;
    if (magma_count < WHEEL_MARK) {
        for (k = 0; k < magma_count; ++k) {
            if ((u8)(MAGMA_S->x[k] + MAGMA_S->w[k]) > x0 && MAGMA_S->x[k] <= x1
                && (u8)(MAGMA_S->y[k] + MAGMA_S->h[k]) > y0 && MAGMA_S->y[k] <= y1)
                return 1;
        }
        return 0;
    }
    // The sweep is inclusive: the 2x2 centre c..c+1 plus r each side, so
    // c-r .. c+1+r on both axes (trap_wheel.c site_ok).
    if (magma_count == WHEEL_MARK) {
        cx = WHEEL_S->hx; cy = WHEEL_S->hy; r = 3;
    } else if (magma_count == THORN_MARK) {
        cx = THORN_S->px; cy = THORN_S->py; r = THORN_S->reach;
    } else {
        return 1;   // a mark this file doesn't know: keep off the whole room
    }
    return (u8)(cx + 2 + r) > x0 && (u8)(cx - r) <= x1
        && (u8)(cy + 2 + r) > y0 && (u8)(cy - r) <= y1;
}

// Any live enemy whose 16x16 box touches tiles x0..x1, y0..y1.
static u8 enemy_near(u8 x0, u8 y0, u8 x1, u8 y1) {
    u8 i;
    entity_t *e = entities;
    i16 l = (i16)x0 << 3, t = (i16)y0 << 3;
    i16 r = ((i16)x1 << 3) + 8, b = ((i16)y1 << 3) + 8;
    for (i = 0; i < MAX_ENTITIES; ++i, ++e) {
        i16 ex, ey;
        if (!(e->flags & EF_ACTIVE) || e->type != ENT_ENEMY) continue;
        ex = FIX8_TO_INT(e->x);
        ey = FIX8_TO_INT(e->y);
        if (ex + 16 > l && ex < r && ey + 16 > t && ey < b) return 1;
    }
    return 0;
}

static u8 hero_within(u8 x0, u8 y0, u8 x1, u8 y1, u8 margin) {
    u8 hx = (u8)((player.x + 8) >> 3);
    u8 hy = (u8)((player.y + 12) >> 3);
    return (u8)(hx + margin) >= x0 && hx <= (u8)(x1 + margin)
        && (u8)(hy + margin) >= y0 && hy <= (u8)(y1 + margin);
}

// Lanes placed so far this build (place()'s locals; WRAM is full).
// The other hazards a lane keeps clear of by area, not by tile, as inclusive
// boxes: every wall slot (wall spikes, presses, shears, the pendulum, the
// pivot; trap_slot_box) and every Glare Sentry dome. A press plate and a
// shear's run are plain floor at rest, so the tile test cannot see them.
#define DRIFT_HZ (TRAP_WALL_MAX + SENTRY_MAX)
typedef struct {
    u8 x[DRIFT_MAX], y[DRIFT_MAX], w[DRIFT_MAX], h[DRIFT_MAX];
    u8 n;
    u8 hz[DRIFT_HZ][4];
    u8 nhz;
} drift_sites_t;

// The four cells across a lane at (x,y): the ring cell, the two lane
// cells and the ring cell beyond, down a column for a horizontal lane,
// along a row for a vertical one. Floor or scenery on the ring, plain floor
// in the lane, and never a Law cell (`big` rooms).
static u8 cross_ok(u8 x, u8 y, u8 horiz, u8 big) {
    u8 t;
    // Each cell is tested as it is read, the lane's first: most sections
    // fail on one tile, so most cost one read.
    if (horiz) {
        t = tile_at(x, y);             if (!PLAIN_FLOOR(t)) return 0;
        t = tile_at(x, (u8)(y + 1));   if (!PLAIN_FLOOR(t)) return 0;
        t = tile_at(x, (u8)(y - 1));   if (!RING_OK(t)) return 0;
        t = tile_at(x, (u8)(y + 2));   if (!RING_OK(t)) return 0;
        return !(big && (LAW_CELL(x, (u8)(y - 1)) || LAW_CELL(x, (u8)(y + 2))));
    }
    t = tile_at(x, y);                 if (!PLAIN_FLOOR(t)) return 0;
    t = tile_at((u8)(x + 1), y);       if (!PLAIN_FLOOR(t)) return 0;
    t = tile_at((u8)(x - 1), y);       if (!RING_OK(t)) return 0;
    t = tile_at((u8)(x + 2), y);       if (!RING_OK(t)) return 0;
    // The ring's Law test covers the lane's: the cells are 3 rows (or
    // columns) apart at most, and both Law boxes are 5 tall and wide.
    return !(big && (LAW_CELL((u8)(x - 1), y) || LAW_CELL((u8)(x + 2), y)));
}

// How long a lane from (x,y) may run (up to the longest), in one pass along
// it: each step's cross section must pass cross_ok, and the run stops at
// the first that fails. site_ok checks the two end caps the same way.
static u8 lane_run(u8 x, u8 y, u8 horiz) {
    u8 n, big = procgen_current_room_is_large;
    u8 lim = (u8)((horiz ? (u8)(drift_w - x) : (u8)(drift_h - y)) - 3);
    if (lim > DRIFT_LEN_MIN + DRIFT_LEN_SPAN - 1)
        lim = DRIFT_LEN_MIN + DRIFT_LEN_SPAN - 1;
    for (n = 0; n < lim; ++n) {
        if (horiz ? !cross_ok((u8)(x + n), y, 1, big)
                  : !cross_ok(x, (u8)(y + n), 0, big)) break;
    }
    return n;
}

// The tests that read no tiles, for a lane at (x,y), w x h tiles,
// horizontal when w > h. Each only gets harder as the lane grows, so
// place() asks them of the shortest lane first and skips the spot without
// reading a tile when even that fails.
static u8 site_cheap(const drift_sites_t *s, u8 x, u8 y, u8 w, u8 h) {
    u8 k;
    u8 x1 = (u8)(x + w - 1), y1 = (u8)(y + h - 1);
    u8 horiz = w > h;
    // Room for the ring, and a tile more to the room's wall.
    if (x < 3 || y < 3 || (u8)(x1 + 4) > drift_w || (u8)(y1 + 4) > drift_h)
        return 0;
    // Never along a door-to-door cross lane (columns 9-10, rows 8-9); a
    // lane may cross one, which only ever speeds or slows the walk.
    if (!horiz && x <= 10 && x1 >= 9) return 0;
    if (horiz && y <= 9 && y1 >= 8) return 0;
    // The wall slots and sentry domes, by area, with the hazard margin
    // site_ok gives tiles (three beside, four past either end). Here, not
    // there: a spot near a press would pay for every tile scan first.
    {
        u8 ex = horiz ? 4 : 3, ey = horiz ? 3 : 4;
        u8 hx0 = (u8)(x - ex), hy0 = (u8)(y - ey);   // clamped below
        u8 hx1 = (u8)(x1 + ex), hy1 = (u8)(y1 + ey);
        if (x < ex) hx0 = 0;
        if (y < ey) hy0 = 0;
        for (k = 0; k < s->nhz; ++k)
            if (s->hz[k][2] >= hx0 && s->hz[k][0] <= hx1
                && s->hz[k][3] >= hy0 && s->hz[k][1] <= hy1) return 0;
    }
    // Two tiles of floor between lanes.
    for (k = 0; k < s->n; ++k) {
        if ((u8)(s->x[k] + s->w[k] + 2) > x && (u8)(x1 + 3) > s->x[k]
            && (u8)(s->y[k] + s->h[k] + 2) > y && (u8)(y1 + 3) > s->y[k])
            return 0;
    }
    return !hero_within(x, y, x1, y1, 4);
}

// A lane at (x,y), w x h tiles, horizontal when w > h, whose sides
// lane_run has passed. Cheap tests first: this runs on a room build, seam
// streams included.
static u8 site_ok(const drift_sites_t *s, u8 x, u8 y, u8 w, u8 h) {
    u8 k;
    u8 x1 = (u8)(x + w - 1), y1 = (u8)(y + h - 1);
    u8 horiz = w > h;
    if (!site_cheap(s, x, y, w, h)) return 0;
    // The two end caps of the ring (corners included), all ring cells.
    for (k = 0; k < 4; ++k) {
        u8 ax = horiz ? (u8)(x - 1) : (u8)(x - 1 + k);
        u8 ay = horiz ? (u8)(y - 1 + k) : (u8)(y - 1);
        u8 bx = horiz ? (u8)(x1 + 1) : ax, by = horiz ? ay : (u8)(y1 + 1);
        u8 ta = tile_at(ax, ay), tb = tile_at(bx, by);
        if (!RING_OK(ta) || !RING_OK(tb)) return 0;
        if (procgen_current_room_is_large
            && (LAW_CELL(ax, ay) || LAW_CELL(bx, by))) return 0;
    }
    if (door_near(x, y, x1, y1)) return 0;
    // Hazards: three tiles clear beside the lane, four past either end.
    {
        u8 ex = horiz ? 4 : 3, ey = horiz ? 3 : 4;
        i8 hx0 = (i8)(x - ex), hy0 = (i8)(y - ey);
        u8 hx1 = (u8)(x1 + ex), hy1 = (u8)(y1 + ey);
        if (magma_near(hx0 < 0 ? 0 : (u8)hx0, hy0 < 0 ? 0 : (u8)hy0, hx1, hy1))
            return 0;
        if (box_has(hx0, hy0, (i8)hx1, (i8)hy1, 1)) return 0;
    }
    // Never on a spawn: no enemy may start on the lane or its ring.
    return !enemy_near((u8)(x - 1), (u8)(y - 1), (u8)(x1 + 1), (u8)(y1 + 1));
}

static void lay(drift_sites_t *s, u8 x, u8 y, u8 w, u8 h, u8 tile) {
    u8 i, j;
    s->x[s->n] = x;
    s->y[s->n] = y;
    s->w[s->n] = w;
    s->h[s->n] = h;
    s->n++;
    for (j = 0; j < h; ++j)
        for (i = 0; i < w; ++i)
            set_raw((u8)(x + i), (u8)(y + j), tile);
}

// Candidate top-left tiles, from (3,3), visited by a prime stride from a
// seeded start. At each, the seeded orientation and then the other: the
// longest lane lane_run allows, else the shortest. At most DRIFT_SPOTS
// spots, so a room build's cost stays flat. Replayed on three cluttered
// Golden Temple courts over all 256 seeds, 48 spots lay a lane every time
// and two lanes for 96% (40 spots missed 1.3%).
#define DRIFT_SPOTS 48

static u8 place(u8 want, u8 seed) {
    drift_sites_t s;
    u8 cols, rows, o, len, step, k, cx, cy;
    u16 n, start;
    s.n = 0;
    if (drift_w < 16 || drift_h < 16) return 0;
    // The wall slots and sentries this room already holds (the traps are
    // placed before the lanes): one banked call per slot, not per spot.
    s.nhz = 0;
    for (k = 0; k < trap_wall_count && k < TRAP_WALL_MAX; ++k)
        trap_slot_box(k, s.hz[s.nhz++]);
    for (k = 0; k < trap_sentry_count && k < SENTRY_MAX; ++k) {
        u8 *b = s.hz[s.nhz++];
        b[0] = SENTRY_S->x[k];
        b[1] = SENTRY_S->y[k];
        b[2] = (u8)(SENTRY_S->x[k] + 1);
        b[3] = (u8)(SENTRY_S->y[k] + 1);
    }
    cols = (u8)(drift_w - 6);
    rows = (u8)(drift_h - 6);
    n = (u16)cols * rows;
    start = (u16)(((u16)seed * 37u) % n);
    // A prime stride that does not divide n visits every candidate once.
    step = (n % 13u) ? 13 : (n % 7u) ? 7 : 1;
    // The candidate index c = cy * cols + cx walks by `step` modulo n with
    // no division per spot (SDCC's are slow): add to the column, carry into
    // the row, and wrap the row (c - n is (cy - rows) * cols + cx).
    cx = (u8)(start % cols);
    cy = (u8)(start / cols);
    for (k = 0; s.n < want && k < DRIFT_SPOTS && (u16)k < n; ++k) {
        u8 x = (u8)(3 + cx), y = (u8)(3 + cy);
        u8 horiz = (u8)((seed ^ k) & 1);
        cx = (u8)(cx + step);
        while (cx >= cols) { cx = (u8)(cx - cols); ++cy; }
        if (cy >= rows) cy = (u8)(cy - rows);
        for (o = 0; o < 2; ++o, horiz ^= 1) {
            if (!site_cheap(&s, x, y, horiz ? DRIFT_LEN_MIN : 2,
                            horiz ? 2 : DRIFT_LEN_MIN)) continue;
            len = lane_run(x, y, horiz);
            if (len < DRIFT_LEN_MIN) continue;
            if (!site_ok(&s, x, y, horiz ? len : 2, horiz ? 2 : len)) {
                len = DRIFT_LEN_MIN;
                if (!site_ok(&s, x, y, horiz ? len : 2, horiz ? 2 : len))
                    continue;
            }
            lay(&s, x, y, horiz ? len : 2, horiz ? 2 : len,
                horiz ? BGT_DRIFT_H : BGT_DRIFT_V);
            break;
        }
    }
    return s.n;
}

static u8 drift_allowed(void) {
    u8 local;
    if (!trap_room_allowed()) return 0;
    local = run_state_dungeon_local();
    // The stage pocket (the Tone Path in Golden Temple, ...) and the Kite
    // Kennel keep their own floors.
    return local != rime_cell && local != kite_cell;
}

void trap_drift_prepare(void) BANKED {
    u8 r, stage, want;
    // The live Tone Path pocket owns byte 641 (its `inside` flag), and its
    // preparation has already run (puzzle_prepare_room_role): leave it.
    if (rime_live == 7) return;
    drift_state = 0;
    if (run_state.world_mode || procgen_current_room_is_boss
        || run_state.bosses_beaten < 6) return;
    stage = run_state.bosses_beaten > 8 ? 8 : run_state.bosses_beaten;
    // Golden Temple (stage index 6) is the drift dungeon: three rooms in
    // five roll for lanes; Bloodmoon and the Void Sanctum two in seven. The
    // trap rules (traps_allowed) then rule out about half. trap_hash's low
    // bits ignore the stage, so each roll takes a modulo.
    r = trap_seed(TRAP_SALT_DRIFT_ROLL);
    if (stage == 6) {
        if ((u8)(r % 5) >= 3) return;
    } else if ((u8)(r % 7) >= 2) return;
    want = (u8)(1 + ((u8)(r / 7) & 1));
    if (!drift_allowed()) return;
    if (!place(want, trap_seed(TRAP_SALT_DRIFT_PLACE))) return;
    drift_state = DRIFT_LIVE;
    drift_upload(0, 0, 0);
}

// ---- The beat and the carry --------------------------------------------------

static void carry(u8 feet_tile, u8 neg) {
    i8 d = neg ? -1 : 1;
    u8 i, t;
    entity_t *e = entities;
    if (feet_tile == BGT_DRIFT_H) {
        if (room_step_ok((i16)(player.x + d), player.y)) player.x += d;
    } else if (feet_tile == BGT_DRIFT_V) {
        if (room_step_ok(player.x, (i16)(player.y + d))) player.y += d;
    }
    for (i = 0; i < MAX_ENTITIES; ++i, ++e) {
        if (!(e->flags & EF_ACTIVE) || e->type != ENT_ENEMY) continue;
        t = room_tile_at_px(FIX8_TO_INT(e->x) + 8, FIX8_TO_INT(e->y) + 12);
        if (t == BGT_DRIFT_H) enemy_try_step(e, d, 0);
        else if (t == BGT_DRIFT_V) enemy_try_step(e, 0, d);
    }
}

void trap_drift_tick(u8 feet_tile) BANKED {
    u8 s, beat, f;
    // The Riftwild's fit maps can leave bit 7 set; lanes never live there.
    if (run_state.world_mode) {
        drift_state = 0;
        return;
    }
    s = drift_state;
    beat = (u8)(s & DRIFT_BEAT_MASK);
    f = (u8)loop_frame_counter;
    if (!(f & 7)) {
        if (++beat >= DRIFT_BEAT_UNITS) {
            beat = 0;
            s ^= DRIFT_NEG;
        } else if (beat == DRIFT_WARN_UNIT) sfx_play(SFX_TICK);
        s = (u8)((s & (DRIFT_LIVE | DRIFT_NEG)) | beat);
        drift_state = s;
    }
    // Art and carry on alternate passes, so neither pass pays for both.
    if (f & 1)
        drift_upload((u8)((f >> 1) & 7), (u8)(s & DRIFT_NEG),
                     (u8)(beat >= DRIFT_WARN_UNIT && (f & 8)));
    else
        carry(feet_tile, (u8)(s & DRIFT_NEG));
}

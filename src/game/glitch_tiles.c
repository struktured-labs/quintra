#pragma bank 43

// #1299: corrupted note plates. From stage 3 an unsolved Rune Sequence
// court may carry one to three decoy plates. Each copies a real plate's
// pitch colour, so at rest it reads as a duplicate note; every 32 frames it
// stutters for four frames into the neighbouring colour of its own palette.
// Its feet contact inflicts a status (mostly Confusion) through the normal
// status_player_apply path, so resistances and #1294's per-hero immunities
// (Corvin shrugs off Confusion, Wolfkin Blind) apply,
// then it discharges to floor. It never resets the phrase or costs a heart.
//
// #1346: the Aether Lattice (Phase Switch) row gets the same decoys, at
// most two, in the rune arrays' spare slot 4 (glitch_tiles.h). `lat`
// below picks the host: 0 a Rune Sequence court, 1 the Lattice row. A
// Lattice decoy is never a row plate (rune_row.c only knows plates 0-3),
// so stepping on one never presses, resets or echoes the phrase.
//
// Decoys are positions, not a tile id: room_tilemap holds an ordinary idle
// note tile, so rendering, palettes, crawlers and pickups treat a decoy like
// any plate. Only VRAM is touched by the stutter, never room_tilemap. Their
// state borrows the Aether Lattice phrase buffer (see glitch_tiles.h).
//
// Solvable without touching one: a decoy needs plain floor over the whole
// body window around it (5 wide, 6 tall: the feet sit low in the body), at
// least 2 tiles from every real plate (outside its 3x3 apron) and 3 from any
// other decoy, so a ring of reachable floor always walks around it.
// scripts/test_glitch_tiles.py proves it per seed with a feet BFS.

#include <gb/gb.h>
#include "core/types.h"
#include "audio/sfx.h"
#include "game/glitch_tiles.h"
#include "game/puzzle.h"
#include "game/room.h"
#include "game/status.h"
#include "render/tiles.h"

static u8 xs8(u8 r) {
    // xorshift8 (7,5,3): full period over 1..255.
    r ^= (u8)(r << 7);
    r ^= (u8)(r >> 5);
    r ^= (u8)(r << 3);
    return r;
}

static u8 plain_floor(u8 t) {
    return t == BGT_FLOOR || t == BGT_FLOOR2 || t == BGT_FLOOR3;
}

static u8 cheb(u8 ax, u8 ay, u8 bx, u8 by) {
    u8 dx = ax > bx ? (u8)(ax - bx) : (u8)(bx - ax);
    u8 dy = ay > by ? (u8)(ay - by) : (u8)(by - ay);
    return dx > dy ? dx : dy;
}

// Status index 0-3 -> the Lattice meta's 2-bit field.
static const u8 kind_of[4] = {
    QSTATUS_CONFUSION, QSTATUS_SLOW, QSTATUS_BLIND, QSTATUS_SEAL
};

static u8 cell(u8 lat, u8 i) {
    return lat ? LGLITCH_CELL(i) : GLITCH_CELL(i);
}

static u8 live(u8 lat) {
    return lat ? LGLITCH_LIVE : GLITCH_LIVE;
}

static void disarm(u8 lat, u8 i) {
    if (lat) LGLITCH_META &= (u8)~(1u << i);
    else GLITCH_LIVE &= (u8)~(1u << i);
}

static u8 site_ok(u8 lat, u8 cx, u8 cy, u8 placed) {
    u8 x, y, i, c;
    for (y = (u8)(cy - 3); y <= (u8)(cy + 2); ++y)
        for (x = (u8)(cx - 2); x <= (u8)(cx + 2); ++x)
            if (!plain_floor(room_tilemap[y][x])) return 0;
    for (i = 0; i < room_rune_count; ++i)
        if (cheb(cx, cy, room_rune_x[i], room_rune_y[i]) < 2) return 0;
    for (i = 0; i < placed; ++i) {
        c = cell(lat, i);
        if (cheb(cx, cy, GLITCH_X(c), GLITCH_Y(c)) < 3) return 0;
    }
    return 1;
}

// Chance in 256 that an eligible court is corrupted, by bosses beaten.
// Stages 1-2 (0-1 beaten) never; stage 3 one in four, rising to one in two.
u8 glitch_chance(u8 bb) BANKED {
    if (bb < 2) return 0;
    if (bb > 8) bb = 8;
    return (u8)(64 + (u8)((u8)(bb - 2) * 11));
}

// ~70% Confusion; the rest split Slow, Blind and Seal (#1293), as an index
// into kind_of.
static u8 kind_index(u8 gseed, u8 i) {
    u8 r = xs8((u8)((u8)(gseed ^ (u8)(i * 0x9D)) | 1));
    return r < 179 ? 0 : r < 205 ? 1 : r < 230 ? 2 : 3;
}

u8 glitch_kind(u8 i) BANKED {
    return kind_of[kind_index(GLITCH_SEED, i)];
}

// The shared roll and placement. Rune courts keep #1299's bytes exactly.
static void prepare(u8 lat, u8 bb, u8 mix_a, u8 mix_b) {
    u8 want, cap, k, idx, cx, cy, n, p, r, gseed;
    if (lat) {
        room_rune_x[4] = room_rune_y[4] = 0xFF;   // LGLITCH_CELL(0), (1)
        LGLITCH_META = 0;
    } else {
        GLITCH_CELL(0) = GLITCH_CELL(1) = GLITCH_CELL(2) = 0xFF;
        GLITCH_LIVE = 0;
    }
    r = (u8)(mix_a ^ 0x5A);
    if (!r) r = 0x5A;
    gseed = r;
    if (!lat) GLITCH_SEED = r;
    if (!room_rune_count || mix_b >= glitch_chance(bb)) return;
    cap = bb < 4 ? 1 : bb < 6 ? 2 : GLITCH_MAX;
    if (lat && cap > LGLITCH_MAX) cap = LGLITCH_MAX;
    r = xs8(r);
    want = (u8)(1 + (r & 3));
    while (want > cap) want = (u8)(want - cap);
    // Scan the 16x12 interior (x 2..17, y 3..14) from a seeded start with a
    // stride coprime to 192, so each candidate is visited once.
    r = xs8(r);
    idx = r;
    while (idx >= 192) idx = (u8)(idx - 192);
    n = 0;
    for (k = 0; k < 192 && n < want; ++k) {
        cx = GLITCH_X(idx);
        cy = GLITCH_Y(idx);
        if (site_ok(lat, cx, cy, n)) {
            r = xs8(r);
            p = room_rune_pitch[(u8)((u8)(r & 7) % room_rune_count)];
            if (lat) {
                if (n) room_rune_y[4] = idx;   // LGLITCH_CELL(1)
                else room_rune_x[4] = idx;     // LGLITCH_CELL(0)
                LGLITCH_META |= (u8)((1u << n)
                    | (u8)(kind_index(gseed, n) << (u8)(2 + 2 * n)));
            } else {
                GLITCH_CELL(n) = idx;
                GLITCH_LIVE |= (u8)(1u << n);
            }
            room_tilemap[cy][cx] = RUNE_IDLE_TILE(p);
            ++n;
        }
        idx = (u8)(idx + 53);
        if (idx >= 192) idx = (u8)(idx - 192);
    }
}

void glitch_prepare(u8 bb, u8 mix_a, u8 mix_b) BANKED {
    prepare(0, bb, mix_a, mix_b);
}

// The row's one folded seed byte (rune_row_prepare's mix, which also picks
// the phrase and mirror) splits into the two bytes #1299 draws from the
// room seed. The split must not be xorshift alone: xorshift8 is linear, so
// the corruption roll and the status roll came out locked together (every
// decorated row rolled Confusion). An odd multiplier breaks that.
void glitch_lattice_prepare(u8 bb, u8 mix, u8 solved) BANKED {
    u8 a = (u8)((u8)(mix * 0x6D) + 0xA5);
    if (solved) {
        room_rune_x[4] = room_rune_y[4] = 0xFF;   // LGLITCH_CELL(0), (1)
        LGLITCH_META = 0;
        return;
    }
    prepare(1, bb, a, (u8)((u8)(xs8((u8)(a | 1)) * 0x3B) + mix));
}

// The stutter colour: the neighbouring pitch that shares the palette
// (pitches 0-2 on the crystal slot, 3-4 on the door slot).
static const u8 stutter_pitch[5] = { 1, 0, 1, 4, 3 };

static void put_tile(u8 x, u8 y, u8 t) {
    VBK_REG = 0;
    set_bkg_tiles(ROOM_BG_MAP_X(x), ROOM_BG_MAP_Y(y), 1, 1, &t);
}

void glitch_tick(u8 tx, u8 ty) BANKED {
    u8 i, c, x, y, phase, t, kind;
    u8 clock = (u8)sys_time;
    u8 lat = (room_puzzle_kind == PUZZLE_PHASE_SWITCH) ? 1 : 0;
    u8 n = lat ? LGLITCH_MAX : GLITCH_MAX;
    for (i = 0; i < n; ++i) {
        if (!(live(lat) & (u8)(1u << i))) continue;
        c = cell(lat, i);
        x = GLITCH_X(c);
        y = GLITCH_Y(c);
        if (tx == x && ty == y) {
            // Discharge: plain floor, then the condition.
            kind = lat ? kind_of[(u8)((LGLITCH_META >> (u8)(2 + 2 * i)) & 3)]
                : glitch_kind(i);
            disarm(lat, i);
            room_tilemap[y][x] = BGT_FLOOR;
            wait_vbl_done();
            put_tile(x, y, BGT_FLOOR);
            VBK_REG = 1;
            t = BGPAL_FLOOR;
            set_bkg_tiles(ROOM_BG_MAP_X(x), ROOM_BG_MAP_Y(y), 1, 1, &t);
            VBK_REG = 0;
            sfx_play(SFX_HIT);
            status_player_apply(kind, 0);
            continue;
        }
        phase = (u8)((u8)(clock + (u8)(i * 11)) & 31);
        if (phase == 0 || phase == 4) {
            t = room_tilemap[y][x];
            if (phase == 0) t = RUNE_IDLE_TILE(stutter_pitch[(u8)(t - BGT_NOTE_0)]);
            put_tile(x, y, t);
        }
    }
}

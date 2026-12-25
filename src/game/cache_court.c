#pragma bank 62

// The Farfold Cache's corner and framing. See cache_court.h.

#include <gb/gb.h>

#include "core/types.h"
#include "content.h"
#include "game/cache_court.h"
#include "game/enemy_ai.h"
#include "game/entity.h"
#include "game/pickup.h"
#include "game/player.h"
#include "game/procgen.h"
#include "game/procgen_spawn.h"
#include "game/room.h"
#include "game/run_state.h"
#include "render/tiles.h"

#define FRAMES  6
#define FRAME_W 8
#define FRAME_H 7
// Floor kept open on the two inner sides, so no framing leaves an 8 px slit.
#define APRON   2
#define POCKETS 3
#define SIDE    29              // the last tile inside the outer wall

// Drawn for the north-west corner (first row at the top wall, first column at
// the side wall) and mirrored to the others. The hero cannot stand right under
// a pillar, so a way through between pillars is three rows high: mirrored, the
// row under one becomes the row above it. The last row has no pillar: in the
// north it borders the lane from the east and west doors, where the hero
// walks with his head four pixels up in it.
//   # pillar  c crystal  x the stage's accent  r rubble under the relic
//   s a lit tile  . floor
// CACHE-FRAMES-BEGIN (test_cache_court.py checks them against the Rust ones)
static const char frame_art[FRAMES][FRAME_H][FRAME_W + 1] = {
    // Four crystals round an open altar.
    { "c....c..",
      "........",
      "..rr....",
      ".srrs...",
      "........",
      "c....c..",
      "........" },
    // A vault with one wide gate.
    { ".......#",
      ".......#",
      "..rr....",
      ".srrs...",
      "........",
      "########",
      "........" },
    // Blocks of cover at three sides.
    { ".....##.",
      ".....##.",
      "..rr....",
      ".srrs...",
      "........",
      "##...##.",
      "........" },
    // A keep with two gates.
    { ".......#",
      ".......#",
      ".rr.....",
      "srrs....",
      "........",
      "###..###",
      "........" },
    // A low wall and a band of the stage's accent.
    { "....x..#",
      "....x..#",
      ".rr....#",
      "srrs...#",
      "........",
      "xxxx....",
      "........" },
    // Two blocks stand between the relic and the room.
    { "........",
      "........",
      ".rr..##.",
      "srrs.##.",
      "........",
      "..##....",
      "........" },
};
// The relic's upper left tile.
static const u8 relic_at[FRAMES][2] = {
    { 2, 2 }, { 2, 2 }, { 2, 2 }, { 1, 2 }, { 1, 2 }, { 1, 2 },
};
// Where the guards stand: the upper left tile of a 16 px body.
static const u8 pocket_at[FRAMES][POCKETS][2] = {
    { { 5, 2 }, { 2, 5 }, { 0, 2 } },
    { { 5, 0 }, { 5, 2 }, { 2, 0 } },
    { { 3, 0 }, { 3, 5 }, { 0, 2 } },
    { { 4, 0 }, { 5, 2 }, { 3, 5 } },
    { { 5, 0 }, { 5, 3 }, { 4, 5 } },
    { { 3, 0 }, { 4, 5 }, { 0, 5 } },
};
// CACHE-FRAMES-END

u8 cache_court_corner;
static u8 court_frame;

static u32 mix32(u32 a, u32 b) {
    u32 x = a ^ (b * 0x9E3779B9UL);
    x ^= x >> 16;
    x *= 0x7FEB352DUL;
    x ^= x >> 15;
    x *= 0x846CA68BUL;
    x ^= x >> 16;
    return x;
}

// A local cell's world tile. size 2 gives a mirrored 16 px body's upper left.
static u8 world(u8 far, u8 k, u8 size) {
    return far ? (u8)(SIDE + 1 - k - size) : (u8)(1 + k);
}

static u8 frame_tile(char c, u8 accent) {
    switch (c) {
        case '#': return BGT_PILLAR;
        case 'c': return BGT_CRYSTAL;
        case 'x': return accent;
        case 'r': return BGT_RUBBLE;
        case 's': return BGT_SWITCH;
    }
    return BGT_FLOOR;
}

void cache_court_stamp(void) BANKED {
    u8 u, v, x, y, tile, accent;
    u8 stage = run_state.bosses_beaten;
    u32 h;
    cache_court_corner = CACHE_COURT_NONE;
    if (run_state_dungeon_local() != run_state_dungeon_cache_cell()) return;
    h = mix32(run_state.run_seed, 0x46415246UL ^ (u32)stage);
    cache_court_corner = (u8)h & 3;
    court_frame = (u8)((u8)(h >> 8) % FRAMES);
    // A room that may hold a disguised secret (puzzle.c, 3 rooms in 32) keeps
    // its cairn or its false wall in the north-west: the relic takes the next
    // corner. Every corner stands clear of every door.
    if (!cache_court_corner
        && ((u8)(procgen_room_seed(run_state.run_seed, run_state.biome_id,
                                   run_state.room_counter) >> 16) & 31) <= 2)
        cache_court_corner = CACHE_COURT_EAST;
    stage %= 9;
    accent = (stage == 2 || stage == 4 || stage == 7)
        ? BGT_SPIKES : BGT_RUBBLE;
    for (v = 0; v < FRAME_H + APRON; ++v) {
        y = world(cache_court_corner & CACHE_COURT_SOUTH, v, 1);
        for (u = 0; u < FRAME_W + APRON; ++u) {
            x = world(cache_court_corner & CACHE_COURT_EAST, u, 1);
            tile = (u < FRAME_W && v < FRAME_H)
                ? frame_tile(frame_art[court_frame][v][u], accent)
                : BGT_FLOOR;
            if (y >= ROOM_H) room_world_bottom[y - ROOM_H][x] = tile;
            else if (x < ROOM_W) room_tilemap[y][x] = tile;
            else room_world_extension[y][x - ROOM_W] = tile;
        }
    }
}

// The altar is rubble, not the lit tile: the pickup's own safety pass would
// push a relic off a switch.
u8 cache_court_spawn_relic(u8 item) BANKED {
    u8 x = world(cache_court_corner & CACHE_COURT_EAST,
                 relic_at[court_frame][0], 2);
    u8 y = world(cache_court_corner & CACHE_COURT_SOUTH,
                 relic_at[court_frame][1], 2);
    return pickup_spawn_farfold_relic(item, FIX8(x << 3), FIX8(y << 3));
}

// The doorway: this close to the arriving hero on both axes.
#define DOOR_CLEAR 32
static u8 by_the_hero(u8 x, u8 y) {
    u8 px = (u8)player.x, py = (u8)player.y;
    return (u8)(x > px ? x - px : px - x) < DOOR_CLEAR
        && (u8)(y > py ? y - py : py - y) < DOOR_CLEAR;
}

static u8 is_guard(const entity_t *e) {
    return (e->flags & EF_ACTIVE) && e->type == ENT_ENEMY;
}

// The next body to move: one beside the hero, or (any) whoever is left.
static u8 pick_guard(u32 placed, u8 any) {
    u8 i;
    for (i = 0; i < MAX_ENTITIES; ++i)
        if (!(placed & ((u32)1 << i)) && is_guard(&entities[i])
            && (any || by_the_hero((u8)entities[i].x, (u8)entities[i].y)))
            return i;
    return 0xFF;
}

static void put_guard(u8 idx, u8 x, u8 y) {
    entities[idx].x = FIX8(x);
    entities[idx].y = FIX8(y);
    procgen_settle_spawn(idx);
}

// Up to three guards stand in the framing's pockets, the ones beside the
// arriving hero first. Spares fill a thin room up to four.
void treasure_cache_prepare(void) BANKED {
    u8 i, k, x, y, count = 0;
    u32 placed = 0;
    for (i = 0; i < MAX_ENTITIES; ++i)
        if (is_guard(&entities[i])) count++;
    for (k = 0; k < POCKETS; ++k) {
        x = (u8)(world(cache_court_corner & CACHE_COURT_EAST,
                       pocket_at[court_frame][k][0], 2) << 3);
        y = (u8)(world(cache_court_corner & CACHE_COURT_SOUTH,
                       pocket_at[court_frame][k][1], 2) << 3);
        if (by_the_hero(x, y)) continue;
        if (count < 4) {
            i = enemy_spawn(k & 1 ? ENEMY_ORC : ENEMY_BLUE_CRAWLER,
                            (u8)(x >> 3), (u8)(y >> 3));
            if (i == 0xFF) return;
            entities[i].ai_data[1] = 60;
            count++;
        } else {
            i = pick_guard(placed, 0);
            if (i == 0xFF) i = pick_guard(placed, 1);
            if (i == 0xFF) return;
        }
        placed |= (u32)1 << i;
        put_guard(i, x, y);
    }
}

// Runs once every body is in (some join after the pockets are filled): nobody
// waits in the doorway, whoever does goes to the far end of the room.
void cache_court_clear_doorway(void) BANKED {
    u8 i;
    u32 placed = 0;
    if (!procgen_current_room_is_large
        || cache_court_corner == CACHE_COURT_NONE) return;
    while ((i = pick_guard(placed, 0)) != 0xFF) {
        placed |= (u32)1 << i;
        put_guard(i, (u8)(232 - (u8)player.x), (u8)(224 - (u8)player.y));
    }
}

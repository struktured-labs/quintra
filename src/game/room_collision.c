#pragma bank 35
// Whole-body collision. Bank 6, then bank 8, ran out of room for the fast
// paths (#527 added the scrolling-room one). Every caller already uses a
// banked call and the tile helpers it uses are NONBANKED, so the bank change
// adds no trampoline.

#include <gb/gb.h>

#include "core/types.h"
#include "game/player.h"
#include "game/entity.h"
#include "game/enemy_grid.h"
#include "game/room.h"
#include "game/waygear.h"
#include "render/tiles.h"
#include "game/puzzle.h"
#include "game/run_state.h"
#include "game/golem_huge.h"
#include "game/sun_golem.h"
#include "game/procgen.h"
#include "game/trap_hazards.h"
#include "zelda_overworld.h"

// player.x+16 > e->x && e->x+w > player.x is -w < dx < 16, which is one
// unsigned range test on dx+w-1 (#527: four signed i16 compares made this
// ~600 cycles, and a boss arena with dropped hearts calls it 15x a loop).
u8 aabb_overlap_player_wide(const entity_t *e) BANKED {
    u8 w = (u8)(e->hitbox >> 4);
    u16 d = (u16)(e->x - player.x) + w - 1;
    if (d >= (u16)(w + 15)) return 0;
    w = (u8)(e->hitbox & 15);
    d = (u16)(e->y - player.y) + w - 1;
    return d < (u16)(w + 15);
}

// Probes at x+13 and y+15 stay inside the 20x17 tilemap when the body
// origin is in this rectangle. Wider coordinates keep the streamed lookup.
#define CLEAR_FAST_X 146
#define CLEAR_FAST_Y 120

static u8 masked_walkable(u8 tile) {
    tile = (u8)(tile & 0x7F);
    // A pit is open air: only the hero may step out over it (and fall).
    // The Waygear gates are tiles BGT_WILD_WATER..BGT_WILD_HOLE (range
    // checked in room_step.c): one test spares walls the seven compares.
    return room_tile_walkable(tile)
        || (u8)(tile - BGT_MAGMA_GLOW) <= (u8)(BGT_MAGMA_MOLTEN - BGT_MAGMA_GLOW)
        || ((u8)(tile - BGT_WILD_WATER) <= (u8)(BGT_WILD_HOLE - BGT_WILD_WATER)
            && WAYGEAR_TILE_PASSABLE(tile));
}

static u8 masked_body_block(u8 tile) {
    tile = (u8)(tile & 0x7F);
    return (u8)(tile == BGT_PILLAR || tile == BGT_BLOCK
        || tile == BGT_BLOCK_TR || tile == BGT_BLOCK_BL
        || tile == BGT_BLOCK_BR);
}

static u8 row_feet(u8 *row, u8 a, u8 b, u8 c) {
    if (!masked_walkable(row[a])) return 0;
    if (b != a && !masked_walkable(row[b])) return 0;
    if (c != a && c != b && !masked_walkable(row[c])) return 0;
    return 1;
}

static u8 row_body(u8 *row, u8 a, u8 b, u8 c) {
    if (masked_body_block(row[a])) return 0;
    if (b != a && masked_body_block(row[b])) return 0;
    if (c != a && c != b && masked_body_block(row[c])) return 0;
    return 1;
}

// One collision tile, masked like room_tile_at_px(). Compact-map tiles are
// read in place; only extension tiles pay the lookup call.
static u8 wide_tile(u8 tx, u8 ty) {
    if (tx < ROOM_W && ty < ROOM_H) return (u8)(room_tilemap[ty][tx] & 0x7F);
    return room_tile_at_px((i16)tx << 3, (i16)ty << 3);
}

// The three probe columns of one row; a repeated column is copied. In a
// world wide on both axes (courts, Riftwild) every in-range row is stored
// (room_tile_at_wide's layout), so one row pointer replaces a banked call
// and a software multiply per tile. A row of the bottom strip is read in
// place whenever the world is taller than the view, wide or not:
// room_tile_at_wide answers it from the stored row without looking at the
// width, and a tall sanctuary paid a far call per tile there (#1226).
// Other shapes keep the per-tile lookup.
static void wide_row(u8 *t, u8 ty, u8 tx0, u8 tx1, u8 tx2) {
    if (ty >= ROOM_H && room_world_height > ROOM_VIEW_H_PX
        && ty < ROOM_WIDE_H_TILES && tx2 < ROOM_WIDE_W_TILES) {
        const u8 *r = room_world_bottom[ty - ROOM_H];
        t[0] = (u8)(r[tx0] & 0x7F);
        t[1] = (u8)(r[tx1] & 0x7F);
        t[2] = (u8)(r[tx2] & 0x7F);
        return;
    }
    if (room_world_width > ROOM_VIEW_W_PX
        && room_world_height > ROOM_VIEW_H_PX
        && ty < ROOM_H && tx2 < ROOM_WIDE_W_TILES) {
        const u8 *c = room_tilemap[ty];
        const u8 *e = room_world_extension[ty];
        t[0] = (u8)((tx0 < ROOM_W ? c[tx0] : e[tx0 - ROOM_W]) & 0x7F);
        t[1] = (u8)((tx1 < ROOM_W ? c[tx1] : e[tx1 - ROOM_W]) & 0x7F);
        t[2] = (u8)((tx2 < ROOM_W ? c[tx2] : e[tx2 - ROOM_W]) & 0x7F);
        return;
    }
    t[0] = wide_tile(tx0, ty);
    t[1] = (tx1 == tx0) ? t[0] : wide_tile(tx1, ty);
    t[2] = (tx2 == tx1) ? t[1] : wide_tile(tx2, ty);
}

u8 room_exit_tile_at(u8 dir, u8 tx, u8 ty) BANKED {
    u8 t;
    if (ty >= (u8)(room_world_height >> 3)) return 0;
    t = room_tile_at_px((i16)tx << 3, (i16)ty << 3);
    if (t == BGT_DOOR) return 1;
    if (run_state.world_mode && t == BGT_PATH
        && (zelda_overworlds[0].screen_grid[run_state.world_screen].edges
            & (u8)(1u << dir))) return 1;
    return room_hidden_secret_kind == HIDDEN_SECRET_WALK
        && ((tx == room_hidden_secret_x && ty == room_hidden_secret_y)
            || (tx == room_hidden_secret_x2 && ty == room_hidden_secret_y2));
}

u8 room_player_push_clear(i16 x, i16 y) BANKED {
    // room.c takes an exit when the body reaches x <= 0, y <= 0,
    // x >= width - 16 or y >= height - 16 over an exit tile. position_clear
    // admits those lines (the hero may walk onto a threshold), so a Bane
    // Brute's 18 px shove from x 8 left Warden field 3 mid-fight and the
    // Sentinel healed to full (#899). Refuse only a push that would take an
    // exit; a threshold line over wall or open floor is unchanged.
    u8 dir = DIR_NONE, tx = 0, ty = 0;
    if (y <= 0) {
        dir = DIR_N; tx = (u8)((x + 8) >> 3); ty = 0;
    } else if (y >= (i16)(room_world_height - 16)) {
        dir = DIR_S; tx = (u8)((x + 8) >> 3);
        ty = (u8)((room_world_height >> 3) - 1);
    } else if (x <= 0) {
        dir = DIR_W; tx = 0; ty = (u8)((y + 12) >> 3);
    } else if (x >= (i16)(room_world_width - 16)) {
        dir = DIR_E; tx = (u8)((room_world_width >> 3) - 1);
        ty = (u8)((y + 12) >> 3);
    }
    if (dir != DIR_NONE && x >= 0 && y >= 0
        && room_exit_tile_at(dir, tx, ty)) return 0;
    // A shove stops at a pit's lip: walking or dashing in is the hero's own
    // choice, a knockback or a stumble never throws them in. Only rooms with
    // pits pay the probe (a boss room's trap bytes are its arena's). A shove
    // onto a magma swell is allowed (bank 35 has no room for the probe): the
    // hit's i-frames cover it, and a burn stumbles the hero back off.
    if (!procgen_current_room_is_boss && trap_pit_count
        && x >= 0 && y >= 0 && room_tile_at_px(x + 8, y + 12) == BGT_PIT)
        return 0;
    return room_player_position_clear(x, y);
}

// #1306: out of line on purpose (golem_huge.h, GOLEM_STATUE_FLAG).
// #1741: the Sun Golem's standing pillars are walls beside it.
static u8 golem_statue_box(i16 x, i16 y) {
    if (GOLEM_STATUE_BOX(x, y)) return 1;
    return SUN_PILLAR_NEAR(y) ? sun_pillar_blocks(x, y) : 0;
}

u8 room_player_position_clear(i16 x, i16 y) BANKED {
    // A negative reads as huge.
    if ((u16)x > (u16)(room_world_width - 16)
        || (u16)y > (u16)(room_world_height - 16)) return 0;
    // #1306: the huge Golem's statue is a wall to the hero (its tiles are
    // drawn straight to VRAM, so the tile probes below never see it).
    if (GOLEM_STATUE_FLAG() && golem_statue_box(x, y)) return 0;
    // Open ground under the whole body: one table scan (as in room_step.c).
    if (enemy_grid_clear((u8)(x + 1), (u8)(y - 1), 12, 16)) return 1;
    // The 12 probes: feet at y+8/y+15 must be walkable, the body at y/y+7
    // must not be a pillar or block, each at x+2/x+8/x+13. (y+7's row is
    // covered by the feet test, see below.) Inside the compact
    // map each row pointer replaces three tile lookups, and a repeated row is
    // one test.
    if (x <= CLEAR_FAST_X && y <= CLEAR_FAST_Y) {
        u8 ux = (u8)x;
        u8 uy = (u8)y;
        u8 tx0 = (u8)((ux + 2) >> 3);
        u8 tx1 = (u8)((ux + 8) >> 3);
        u8 tx2 = (u8)((ux + 13) >> 3);
        u8 ty = (u8)((uy + 8) >> 3);
        u8 ty2;
        u8 *row = room_tilemap[ty];
        if (!row_feet(row, tx0, tx1, tx2)) return 0;
        ty2 = (u8)((uy + 15) >> 3);
        if (ty2 != ty) {
            row = room_tilemap[ty2];
            if (!row_feet(row, tx0, tx1, tx2)) return 0;
        }
        // The body's second row (y+7) needs no test of its own: when it is
        // not the y row it is the y+8 row the feet just passed, and no
        // walkable tile is a body block.
        return row_body(room_tilemap[(u8)(uy >> 3)], tx0, tx1, tx2);
    }
    // Scrolling rooms (#527): the same 12 probes, but each distinct tile is
    // fetched once (3 columns, at most 3 rows) and compact-map tiles are read
    // directly. The old per-probe room_tile_at_px calls made walking in the
    // courts lag about half its frames. The world-size check above keeps
    // every coordinate in u8.
    {
        u8 ux = (u8)x;
        u8 uy = (u8)y;
        u8 tx0 = (u8)((ux + 2) >> 3);
        u8 tx1 = (u8)((ux + 8) >> 3);
        u8 tx2 = (u8)((ux + 13) >> 3);
        u8 ty = (u8)((uy + 8) >> 3);
        u8 ty2;
        u8 t[3];
        wide_row(t, ty, tx0, tx1, tx2);
        if (!row_feet(t, 0, 1, 2)) return 0;
        ty2 = (u8)((uy + 15) >> 3);
        if (ty2 != ty) {
            wide_row(t, ty2, tx0, tx1, tx2);
            if (!row_feet(t, 0, 1, 2)) return 0;
        }
        // As above: the y+7 row was the first feet row. Every ground enemy's
        // step in a scrolling room pays this, so the fetch it saves is what
        // keeps a crowded one at video rate (test_fold_bloom_busy).
        wide_row(t, (u8)(uy >> 3), tx0, tx1, tx2);
        return row_body(t, 0, 1, 2);
    }
}

// A floor hazard is a readable positional tax, never a soft-lock. The
// stumble never lands on another hazard: spikes, void, magma, and (#1413)
// a thorn bloom's thorns or a spike wheel's ball, so a hit on a ring's side
// band never steps onto the next thorn of the same ring.
void room_stumble_off_hazard(void) BANKED {
    static const i8 dx[4] = { 0, 8, 0, -8 };
    static const i8 dy[4] = { -8, 0, 8, 0 };
    u8 i;
    for (i = 0; i < 4; ++i) {
        ppos_t nx = (ppos_t)(player.x + dx[i]);
        ppos_t ny = (ppos_t)(player.y + dy[i]);
        {
            u8 tile = room_tile_at_px(nx + 8, ny + 12);
            if (tile == BGT_SPIKES || tile == BGT_VOID || tile == BGT_THORN
                || tile == BGT_WHEEL_BALL
                || (u8)(tile - BGT_MAGMA_GLOW)
                    <= (u8)(BGT_MAGMA_MOLTEN - BGT_MAGMA_GLOW))
                continue;
        }
        if (room_player_push_clear(nx, ny)) {
            player.x = nx;
            player.y = ny;
            return;
        }
    }
}

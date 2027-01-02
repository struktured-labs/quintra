#pragma bank 11

#include <gb/gb.h>

#include "core/types.h"
#include "game/riftwild_setpiece.h"
#include "game/room.h"
#include "game/riftwild_den.h"
#include "game/riftwild_hidden.h"
#include "game/riftwild_secret.h"
#include "game/riftwild_chart.h"
#include "game/run_state.h"
#include "render/tiles.h"

// Cell (x, y) of the 31 x 31 field: the 20 x 17 room, its east strip, or
// the bottom band. Row walkers step the pointer and switch onto the east
// strip at x == ROOM_W (rows above ROOM_H only).
static u8 *world_cell(u8 x, u8 y) {
    if (y < ROOM_H) {
        if (x < ROOM_W) return &room_tilemap[y][x];
        return &room_world_extension[y][x - ROOM_W];
    }
    return &room_world_bottom[y - ROOM_H][x];
}

static u8 world_tile(u8 x, u8 y) {
    return *world_cell(x, y);
}

static void world_put(u8 x, u8 y, u8 tile) {
    *world_cell(x, y) = tile;
}

static u8 climate_floor(u8 zone) {
    if (zone == 0) return BGT_WILD_SNOW;
    if (zone == 4) return BGT_WILD_MUD;
    if (zone == 5) return BGT_WILD_SAND;
    return BGT_GRASS;
}

static u8 feature_floor(u8 tile, u8 base) {
    return tile == BGT_GRASS || tile == base;
}

// Keep the tiny reciprocal-edge rule resident with the terrain painter.
// zelda_overworlds[] is switchable-bank data owned by the generator; reading
// its pointer directly from bank 11 aliases unrelated ROM on real hardware.
static u8 horizontal_open(u8 row, u8 col) {
    return !((row == 1 && col == 2)
        || (row == 2 && col == 0)
        || (row == 3 && col == 3)
        || (row == 4 && col == 1));
}

static u8 vertical_open(u8 row, u8 col) {
    return !((row == 0 && col == 4)
        || (row == 1 && col == 1)
        || (row == 2 && col == 3)
        || (row == 3 && col == 0)
        || (row == 4 && col == 4));
}

static u8 terrain_edges(u8 screen) {
    u8 row = (u8)(screen / 6);
    u8 col = (u8)(screen - row * 6);
    u8 edges = 0;
    if (row && vertical_open((u8)(row - 1), col)) edges |= 0x01;
    if (col < 5 && horizontal_open(row, col)) edges |= 0x02;
    if (row < 5 && vertical_open(row, col)) edges |= 0x04;
    if (col && horizontal_open(row, (u8)(col - 1))) edges |= 0x08;
    return edges;
}

// Diamond-shaped geography reads cleanly at 8px while avoiding noisy single
// tile scatter. Existing paths, portals, landmarks, and capability gates are
// never overwritten, so terrain can be dramatic without invalidating a route.
// The diamond test is dx * ry + dy * rx <= rx * ry. Both terms move by
// one radius per step, so they are kept as running sums (no multiply per
// cell), and each row is walked by pointer (#755). Same cells, same order.
// Every caller's radii are at most 8 (the largest is 5 + 3), so both terms
// are at most 64 and every sum fits a byte.
static void stamp_land(u8 cx, u8 cy, u8 rx, u8 ry, u8 tile, u8 base) {
    u8 x, y, x0, lim, dxv0, dyv, v;
    u8 *p;
    lim = (u8)(rx * ry);
    x0 = cx > rx ? (u8)(cx - rx) : 1;
    y = cy > ry ? (u8)(cy - ry) : 1;
    dxv0 = (u8)((u8)(x0 > cx ? x0 - cx : cx - x0) * ry);
    dyv = (u8)((u8)(y > cy ? y - cy : cy - y) * rx);
    for (; y <= (u8)(cy + ry) && y < ROOM_WIDE_H_TILES - 1; ++y) {
        v = dxv0;
        p = world_cell(x0, y);
        for (x = x0; x <= (u8)(cx + rx) && x < ROOM_WIDE_W_TILES - 1; ++x) {
            if (x == ROOM_W && y < ROOM_H) p = room_world_extension[y];
            if ((u8)(v + dyv) <= lim && feature_floor(*p, base)) *p = tile;
            ++p;
            if (x < cx) v -= ry;
            else v += ry;
        }
        if (y < cy) dyv -= rx;
        else dyv += rx;
    }
}

static void carve_edge_mouths(u8 edges, u8 base) {
    u8 i, d;
    // Six-tile natural thresholds replace the dungeon-like two-tile doorway.
    // Boundary cells stay PATH because the transition detector needs a clear
    // authored edge; the next two rows/columns flare into the local climate.
    if (edges & 0x01) for (d = 0; d < 3; ++d) for (i = 7; i <= 12; ++i)
        world_put(i, d, d == 0 || (i >= 9 && i <= 10) ? BGT_PATH : base);
    if (edges & 0x04) for (d = 0; d < 3; ++d) for (i = 7; i <= 12; ++i)
        world_put(i, (u8)(30 - d), d == 0 || (i >= 9 && i <= 10)
            ? BGT_PATH : base);
    if (edges & 0x08) for (d = 0; d < 3; ++d) for (i = 6; i <= 11; ++i)
        world_put(d, i, d == 0 || (i >= 8 && i <= 9) ? BGT_PATH : base);
    if (edges & 0x02) for (d = 0; d < 3; ++d) for (i = 6; i <= 11; ++i)
        world_put((u8)(30 - d), i, d == 0 || (i >= 8 && i <= 9)
            ? BGT_PATH : base);
}

static u8 hollow_reward_screen(void) {
    u8 step = run_state.bosses_beaten;
    static const u8 reward[3] = { 5, 22, 35 };
    if (step) step--;
    while (step >= DUNGEONS_PER_REGION)
        step = (u8)(step - DUNGEONS_PER_REGION);
    return reward[step];
}

static void hollow_world_apply(u8 base) {
    u8 x, y;
    // Erase the living world's meaning rather than merely dimming it:
    // flowers become broken earth, shorelines choke with dead reeds, and
    // strips of remembered ground survive as bone-pale snow/mud islands.
    for (y = 1; y < ROOM_WIDE_H_TILES - 1; ++y) {
        for (x = 1; x < ROOM_WIDE_W_TILES - 1; ++x) {
            u8 tile = world_tile(x, y);
            // #2089: the fairy ring keeps its meadow, so its heart can be
            // stood in and swung from in the Hollow too (the only flowers
            // left there). force_ring() rings are stamped after this pass.
            if (tile == BGT_WILD_FLOWER
                && (riftwild_setpiece_id != RIFT_RING_PIECE
                    || (u8)(x - riftwild_setpiece_x) >= RIFT_RING_SIZE
                    || (u8)(y - riftwild_setpiece_y) >= RIFT_RING_SIZE))
                world_put(x, y, BGT_WILD_HOLE);
            // Shoreline reeds: riftwild_hollow_reeds() below (a coherent
            // fringe, not the old water/reed checkerboard).
            else if ((tile == BGT_GRASS || tile == base)
                && ((u8)(x * 3 + y * 5 + run_state.world_screen) & 15) < 3)
                world_put(x, y, (x & 1) ? BGT_WILD_MUD : BGT_WILD_SNOW);
        }
    }
    // Hollow-only relics sit in the far matching sector. Carve an obvious
    // broken processional road from the shared cross so the reward is gated
    // by finding the counterpart field and surviving it, never by collision.
    if (run_state.world_screen == hollow_reward_screen()) {
        for (y = 9; y <= 25; ++y) {
            world_put(9, y, BGT_PATH);
            world_put(10, y, BGT_PATH);
        }
        for (x = 9; x <= 27; ++x) {
            world_put(x, 24, BGT_PATH);
            world_put(x, 25, BGT_PATH);
        }
        for (y = 23; y <= 27; ++y)
            for (x = 24; x <= 28; ++x)
                world_put(x, y, BGT_WILD_SNOW);
        world_put(25, 23, BGT_CRYSTAL);
        world_put(27, 23, BGT_CRYSTAL);
        world_put(25, 27, BGT_CRYSTAL);
        world_put(27, 27, BGT_CRYSTAL);
    }
}

void riftwild_terrain_apply(u8 seed_low) BANKED {
    u8 x, y;
    u8 zone = (u8)(run_state.world_screen / 6);
    // All 32 seed bits steer the climate silhouettes (audit L3), so two
    // runs no longer share 92% of every field.
    u8 salt = (u8)(riftwild_field_salt(3) ^ seed_low);
    u8 base = climate_floor(zone);
    // procgen.c stamps a woken arch, vault or stair portal just before this
    // pass; the terrain below must leave it a clearing (#900), and
    // riftwild_arch_ring() re-stamps it (the return landing paints over it).
    u8 arch = (u8)(world_tile(RIFTWILD_ARCH_X, RIFTWILD_ARCH_Y) == BGT_PORTAL);

    // Broad regional ground first: frost north, wetlands south-west, dunes
    // south-east. The middle belts retain grass beneath their stronger forms.
    if (base != BGT_GRASS) {
        for (y = 1; y < ROOM_WIDE_H_TILES - 1; ++y) {
            u8 *p = world_cell(1, y);
            for (x = 1; x < ROOM_WIDE_W_TILES - 1; ++x) {
                if (x == ROOM_W && y < ROOM_H) p = room_world_extension[y];
                if (*p == BGT_GRASS) *p = base;
                ++p;
            }
        }
    }

    if (zone == 0) {
        // Frostfell: a frozen lake basin and a hard northern mountain crown.
        stamp_land((u8)(18 + (salt & 7)), (u8)(19 + ((salt >> 3) & 3)),
            (u8)(5 + ((salt >> 5) & 3)), 5, BGT_WILD_WATER, base);
        stamp_land((u8)(4 + ((salt >> 1) & 7)), 5, 6, 3,
            BGT_WILD_MOUNTAIN, base);
    } else if (zone == 1) {
        // Lakewood: dense old growth bends around one large blue lake.
        stamp_land((u8)(5 + (salt & 7)), (u8)(20 + ((salt >> 3) & 3)),
            (u8)(5 + ((salt >> 6) & 1)), 5, BGT_WILD_WATER, base);
        stamp_land((u8)(20 + ((salt >> 1) & 7)), (u8)(5 + ((salt >> 2) & 3)),
            6, 4, BGT_TREE, base);
        stamp_land((u8)(4 + ((salt >> 4) & 3)), 6, 3, 3, BGT_TREE, base);
    } else if (zone == 2) {
        // High ridge: two staggered masses make genuine mountain passes.
        stamp_land((u8)(5 + (salt & 7)), 7, 7, 4,
            BGT_WILD_MOUNTAIN, base);
        stamp_land((u8)(18 + ((salt >> 2) & 7)), 22, 7, 4,
            BGT_WILD_MOUNTAIN, base);
        // #1267: a broad sinkhole field with a fissure running down from
        // it, not a 3x3 patch to step round. Trail tiles are PATH, which a
        // stamp never writes, so they bridge it.
        stamp_land((u8)(22 + ((salt >> 5) & 3)), 6, 7, 4,
            BGT_WILD_HOLE, base);
        stamp_land((u8)(20 + ((salt >> 5) & 3)), 12, 4, 3,
            BGT_WILD_HOLE, base);
    } else if (zone == 3) {
        // Riverplain: a connected meander and broad central lake. PATH cells
        // survive as visible bridges wherever a route crosses the water.
        u8 river = (u8)(4 + (salt & 7));
        // #900: route the stream past an arch rather than through its ring
        // (rows 7-9, columns 9-11). Only the westmost start (4) clears it
        // on the west; any other start takes the eastmost one (11), whose
        // channel runs at columns 12-14 by row 6.
        if (arch && river > 4) river = 11;
        for (y = 1; y < ROOM_WIDE_H_TILES - 1; ++y) {
            if ((y & 3) == 0 && river < 23) river++;
            for (x = river; x <= (u8)(river + 2); ++x)
                if (feature_floor(world_tile(x, y), base))
                    world_put(x, y, BGT_WILD_WATER);
        }
        stamp_land((u8)(20 + ((salt >> 5) & 3)), (u8)(20 + ((salt >> 3) & 3)), 6, 5,
            BGT_WILD_WATER, base);
    } else if (zone == 4) {
        // Mire: mud is traversable; pools, reeds, stumps, and sinkholes shape
        // slower-looking lanes without adding hidden movement penalties.
        stamp_land((u8)(5 + (salt & 7)), 7, 5, 4,
            BGT_WILD_WATER, base);
        stamp_land((u8)(20 + ((salt >> 3) & 7)), 21, 6, 5,
            BGT_WILD_REEDS, base);
        // #1267: the Mire keeps its 3x3: its pools and reeds already hold
        // it near the open-ground floor (test_riftwild_tiles, field 29).
        stamp_land((u8)(5 + ((salt >> 6) & 3)), 24, 3, 3,
            BGT_WILD_HOLE, base);
        stamp_land((u8)(22 + ((salt >> 1) & 3)), 6, 3, 3,
            BGT_WILD_STUMP, base);
    } else {
        // Sunscar: open sand, a broken canyon, mountain teeth, and one oasis.
        stamp_land((u8)(5 + (salt & 7)), 7, 6, 3,
            BGT_WILD_MOUNTAIN, base);
        // #1267: the broken canyon is a wide black rift, not a crack.
        stamp_land((u8)(18 + ((salt >> 3) & 7)), 22, 8, 4,
            BGT_WILD_HOLE, base);
        stamp_land((u8)(12 + ((salt >> 3) & 3)), 18, 4, 2,
            BGT_WILD_HOLE, base);
        stamp_land(24, 7, 4, 3, BGT_WILD_WATER, base);
        stamp_land(24, 7, 5, 4, BGT_WILD_FLOWER, base);
        stamp_land(24, 7, 3, 2, BGT_WILD_WATER, base);
    }

    if (run_state.world_screen == 0 || run_state.world_screen == 8
        || run_state.world_screen == 21) riftwild_return_landing(base);
    // One authored set piece and seeded clumps per ordinary field. Before
    // the Hollow pass so the counterpart world erodes them like the rest.
    riftwild_setpiece_apply(base);
    if (RUN_RIFTWILD_IS_HOLLOW()) {
        hollow_world_apply(base);
        riftwild_hollow_reeds();
    }
    carve_edge_mouths(terrain_edges(run_state.world_screen), base);
    riftwild_den_stamp_field();   // hidden den clearing, after all terrain
    // #1267: a SCAR den (the only stamp with a pillar on a sinkhole-ringed
    // island) becomes a 7x7 black pit with only the stair tile standing:
    // three tiles of sinkhole on every side, not a ring to step over. Here,
    // not in riftwild_den.c: bank 18 is at its floor.
    if (world_tile(23, 21) == BGT_PILLAR
        && world_tile(21, 19) == BGT_WILD_HOLE)
        for (y = 21; y <= 23; ++y)
            for (x = 23; x <= 25; ++x)
                if (x != RIFT_DEN_TELL_X || y != RIFT_DEN_TELL_Y)
                    world_put(x, y, BGT_WILD_HOLE);
    riftwild_ring_stamp_field();  // an opened fairy ring keeps its stair
    riftwild_secret_stamp_field();   // the field secret, after the den pass
    if (arch) riftwild_arch_ring(base);
    riftwild_chart_record();      // the Compass terrain chart (#291)
}

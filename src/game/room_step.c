#pragma bank 30
// #1166: the champion's step check, moved out of room.c (bank 1 had no room
// for its cell dedupe, nor bank 35 beside the other whole-body collision).
// Its tile helpers are NONBANKED, so each probe stays a plain call.

#include <gb/gb.h>

#include "core/types.h"
#include "game/room.h"
#include "game/waygear.h"
#include "game/puzzle.h"
#include "render/tiles.h"
#include "game/golem_huge.h"

static u8 step_hidden_walk_at(u8 tx, u8 ty) {
    return room_hidden_secret_kind == HIDDEN_SECRET_WALK
        && ((tx == room_hidden_secret_x && ty == room_hidden_secret_y)
            || (tx == room_hidden_secret_x2 && ty == room_hidden_secret_y2));
}

// #1152: the Waygear gates are tiles BGT_WILD_WATER..BGT_WILD_HOLE, so one
// range test spares floor and walls WAYGEAR_TILE_PASSABLE's seven compares
// on this, the hero's hottest probe; that saving pays for the pit's test.
#if BGT_GATE_BOULDER < BGT_WILD_WATER || BGT_GATE_WATER < BGT_WILD_WATER \
    || BGT_GATE_CHASM < BGT_WILD_WATER || BGT_GATE_THORNS < BGT_WILD_WATER \
    || BGT_GATE_VENT < BGT_WILD_WATER || BGT_GATE_VENT > BGT_WILD_HOLE \
    || BGT_GATE_BOULDER > BGT_WILD_HOLE || BGT_GATE_CHASM > BGT_WILD_HOLE
#error "a Waygear gate tile left the BGT_WILD_WATER..BGT_WILD_HOLE range"
#endif

static u8 is_walkable_at(i16 px, i16 py) {
    u8 t = room_tile_at_px(px, py);
    // A trap pit (BGT_PIT) is walkable: stepping in is how you fall. So are
    // a magma swell's glow and molten lava (#1374), one range with the pit.
    if ((u8)(t - BGT_MAGMA_GLOW) <= (u8)(BGT_MAGMA_MOLTEN - BGT_MAGMA_GLOW))
        return 1;
    if ((u8)(t - BGT_WILD_WATER) <= (u8)(BGT_WILD_HOLE - BGT_WILD_WATER)
        && WAYGEAR_TILE_PASSABLE(t)) return 1;
    // Keep this rare branch on the champion path, not room_tile_at_px(): that
    // generic accessor is the hottest enemy/projectile collision primitive
    // and paying four hidden-coordinate comparisons for every bullet cost two
    // gameplay loops per three-second performance sample.
    if (t == BGT_WALL && step_hidden_walk_at((u8)(px >> 3), (u8)(py >> 3)))
        return 1;
    return room_tile_walkable(t);
}

// Most scenery deliberately uses a Zelda-style feet collision box, allowing
// the upper sprite to overlap a wall.  Crates and the small stone pillars are
// physical objects, though: entering either through its lower edge looks like
// clipping through it.  Treat their whole visible body as solid.
static u8 is_full_body_obstacle_at(i16 px, i16 py) {
    u8 t = room_tile_at_px(px, py);
    return (t == BGT_PILLAR
         || t == BGT_BLOCK || t == BGT_BLOCK_TR
         || t == BGT_BLOCK_BL || t == BGT_BLOCK_BR);
}

// A 12px-wide collision box can straddle three 8px tiles. Checking only its
// corners lets a one-tile pillar sit invisibly beneath the body's centre:
// the hero can walk through its lower edge and become trapped on the far
// side. Sample the centre column as well as both edges for every move:
// columns x + 2, 8, 13; feet rows y + 8, 15; body rows y, y + 7.
//
// #1166: both tests answer from the sample's tile cell alone, so a column or
// row in the same cell as the one before it is the same answer, and the
// step is refused at the first blocked sample. The bounds check comes first,
// so every sample is on the non-negative grid. Same answers, 4-8 probes a
// step in place of 12.
static u8 feet_row_clear(i16 x, i16 py, u8 cols) {
    if (!is_walkable_at(x + 2, py)) return 0;
    if ((cols & 1) && !is_walkable_at(x + 8, py)) return 0;
    if ((cols & 2) && !is_walkable_at(x + 13, py)) return 0;
    return 1;
}

static u8 body_row_clear(i16 x, i16 py, u8 cols) {
    if (is_full_body_obstacle_at(x + 2, py)) return 0;
    if ((cols & 1) && is_full_body_obstacle_at(x + 8, py)) return 0;
    if ((cols & 2) && is_full_body_obstacle_at(x + 13, py)) return 0;
    return 1;
}

// #1306: out of line on purpose (golem_huge.h, GOLEM_STATUE_FLAG).
static u8 golem_statue_box(i16 x, i16 y) {
    return GOLEM_STATUE_BOX(x, y) ? 1 : 0;
}

// Walking and damage knockback now share the same complete collision
// contract. There is deliberately no "already overlapping" exception here:
// it turned a one-pixel controller route into a tunnel through scenery.
u8 room_player_step_allowed(i16 nx, i16 y) BANKED {
    u8 c0, c1, c2, cols;
    if (!room_player_position_in_bounds(nx, y)) return 0;
    // #1306: the huge Golem's statue is a wall (golem_huge.h).
    if (GOLEM_STATUE_FLAG() && golem_statue_box(nx, y)) return 0;
    c0 = (u8)((u16)(nx + 2) >> 3);
    c1 = (u8)((u16)(nx + 8) >> 3);
    c2 = (u8)((u16)(nx + 13) >> 3);
    cols = (u8)((c1 != c0 ? 1 : 0) | (c2 != c1 ? 2 : 0));
    if (!feet_row_clear(nx, y + 8, cols)) return 0;
    if (((u16)(y + 15) >> 3) != ((u16)(y + 8) >> 3)
        && !feet_row_clear(nx, y + 15, cols)) return 0;
    if (!body_row_clear(nx, y, cols)) return 0;
    if (((u16)(y + 7) >> 3) != ((u16)y >> 3)
        && !body_row_clear(nx, y + 7, cols)) return 0;
    return 1;
}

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
#include "game/sun_golem.h"
#include "game/briar_snake.h"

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

// #1166 round 4: the probes take tile cells, not pixels. Every sample is
// on the non-negative grid (the bounds check runs first), where
// room_tile_at_px answers from (px >> 3, py >> 3) alone, so a cell on the
// 20x17 compact map is read in place and only an off-map cell pays the
// call. Same tiles, same order, same answers.
static u8 step_tile(u8 tx, u8 ty) {
    if (tx < ROOM_W && ty < ROOM_H) return (u8)(room_tilemap[ty][tx] & 0x7F);
    return room_tile_at_px((i16)tx << 3, (i16)ty << 3);
}

static u8 is_walkable_cell(u8 tx, u8 ty) {
    u8 t = step_tile(tx, ty);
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
    if (t == BGT_WALL && step_hidden_walk_at(tx, ty)) return 1;
    return room_tile_walkable(t);
}

// Most scenery deliberately uses a Zelda-style feet collision box, allowing
// the upper sprite to overlap a wall.  Crates and the small stone pillars are
// physical objects, though: entering either through its lower edge looks like
// clipping through it.  Treat their whole visible body as solid.
static u8 is_full_body_obstacle_cell(u8 tx, u8 ty) {
    u8 t = step_tile(tx, ty);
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
// step is refused at the first blocked sample. Same answers, 4-8 probes a
// step in place of 12.
static u8 step_c0, step_c1, step_c2, step_cols;

static u8 feet_row_clear(u8 ty) {
    if (!is_walkable_cell(step_c0, ty)) return 0;
    if ((step_cols & 1) && !is_walkable_cell(step_c1, ty)) return 0;
    if ((step_cols & 2) && !is_walkable_cell(step_c2, ty)) return 0;
    return 1;
}

static u8 body_row_clear(u8 ty) {
    if (is_full_body_obstacle_cell(step_c0, ty)) return 0;
    if ((step_cols & 1) && is_full_body_obstacle_cell(step_c1, ty)) return 0;
    if ((step_cols & 2) && is_full_body_obstacle_cell(step_c2, ty)) return 0;
    return 1;
}

// #1306: out of line on purpose (golem_huge.h, GOLEM_STATUE_FLAG).
// #1741: the Sun Golem's standing pillars are walls beside it.
static u8 golem_statue_box(i16 x, i16 y) {
    if (GOLEM_STATUE_BOX(x, y)) return 1;
    return SUN_PILLAR_NEAR(y) ? sun_pillar_blocks(x, y) : 0;
}

// Walking and damage knockback now share the same complete collision
// contract. There is deliberately no "already overlapping" exception here:
// it turned a one-pixel controller route into a tunnel through scenery.
u8 room_player_step_allowed(i16 nx, i16 y) BANKED {
    u8 r0, r1;
    if (!room_player_position_in_bounds(nx, y)) return 0;
    // #1306: the huge Golem's statue is a wall (golem_huge.h).
    if (GOLEM_STATUE_FLAG() && golem_statue_box(nx, y)) return 0;
    // #1726: so is Briar Crown's grown tail. br_wall is 0 outside its fight.
    if (br_wall && briar_wall_blocks(nx, y)) return 0;
    step_c0 = (u8)((u16)(nx + 2) >> 3);
    step_c1 = (u8)((u16)(nx + 8) >> 3);
    step_c2 = (u8)((u16)(nx + 13) >> 3);
    step_cols = (u8)((step_c1 != step_c0 ? 1 : 0)
                     | (step_c2 != step_c1 ? 2 : 0));
    r0 = (u8)((u16)(y + 8) >> 3);
    r1 = (u8)((u16)(y + 15) >> 3);
    if (!feet_row_clear(r0)) return 0;
    if (r1 != r0 && !feet_row_clear(r1)) return 0;
    r0 = (u8)((u16)y >> 3);
    r1 = (u8)((u16)(y + 7) >> 3);
    if (!body_row_clear(r0)) return 0;
    if (r1 != r0 && !body_row_clear(r1)) return 0;
    return 1;
}

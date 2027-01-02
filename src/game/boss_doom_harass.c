#pragma bank 62   /* lane 2's bank (bank-map.txt) */
// The Doom omen's harassment (#2083). See boss_doom_harass.h.
//
// Carmelo, beta261: the safe cells were a rest. Every boss pauses its own
// attacks for the omen and the omen clears the shots in flight, so nothing
// reached a hero who stood still on a cell. Now a lane opens at a steady pace:
//   WARN   a spark marks the row (or column) 1 tile outside the hero's cell,
//          on the side the shot will come from, for H_WARN ticks;
//   FIRE   a straight boss shot starts H_LEAD tiles further out on that lane
//          and crosses the cell.
// The lane runs across the cell's longer side, so one step along it dodges:
// holding a cell is a skill, never a wall. A hit is one point and the usual
// knockback, which can push a careless hero off the cell before the strike.
// The pace rises with the stage; Easy warns longer and opens fewer lanes.
#include <gb/gb.h>

#include "core/rng.h"   // rng_mod8: a plain modulo, no draw from the stream
#include "core/types.h"
#include "game/boss_doom.h"
#include "game/boss_doom_harass.h"
#include "game/boss_projectile.h"
#include "game/entity.h"
#include "game/player.h"
#include "game/room.h"
#include "game/run_state.h"
#include "render/tiles.h"

#define H_GRACE      40   // ticks to reach a cell (Easy 60)
#define H_WARN       24   // the spark before the shot (Easy 36)
#define H_LEAD       5    // tiles from the cell's edge to the shot's start
#define H_TAIL       16   // no new lane this close to the strike

static u8 h_at;           // ticks until the pending lane fires; 0 = none
static u8 h_axis;         // 0: the shot runs along a row, 1: down a column
static i8 h_dir;          // +1 / -1 along the lane
static u8 h_lane;         // the row or column (tiles)
static u8 h_from;         // the shot's start on the other axis (tiles)
static u8 h_side;         // alternates the side a lane comes from

void boss_doom_harass_reset(void) BANKED { h_at = 0; h_side = 0; }

static u8 period(void) {
    u8 s = run_state.bosses_beaten, p;
    if (s > 8) s = 8;                        // the Unnamer paces as stage 9
    p = (u8)(32 - 2 * s);                    // 32 ticks at stage 1, 16 at 9
    if (RUN_IS_EASY()) p = (u8)(p + (p >> 1));
    return p;
}

static u8 clamp_tile(i16 t, u8 limit) {
    if (t < 1) return 1;
    if (t > (i16)limit - 2) return (u8)(limit - 2);
    return (u8)t;
}

// Open a lane through the cell the hero stands on, or through the hero.
static void open_lane(u8 warn) {
    u8 tx = (u8)((u8)(player.x + 8) >> 3), ty = (u8)((u8)(player.y + 12) >> 3);
    u8 x0 = tx, y0 = ty, w = 1, h = 1, spark;
    u8 wt = (u8)(room_world_width >> 3), ht = (u8)(room_world_height >> 3);
    boss_doom_hero_cell(&x0, &y0, &w, &h);
    // Across the longer side: a tall cell is crossed by a row.
    h_axis = w > h;
    // Alternate sides, without a draw from the fight's random stream.
    h_side ^= 1;
    h_dir = h_side ? 1 : -1;
    if (!h_axis) {
        h_lane = ty;
        spark = h_dir > 0 ? (u8)(x0 - 1) : (u8)(x0 + w);
        h_from = clamp_tile(h_dir > 0 ? (i16)x0 - 1 - H_LEAD : (i16)x0 + w + H_LEAD, wt);
        fx_spawn(SPR_FX_IMPACT, 7, (i16)spark * 8, (i16)h_lane * 8, warn);
    } else {
        h_lane = tx;
        spark = h_dir > 0 ? (u8)(y0 - 1) : (u8)(y0 + h);
        h_from = clamp_tile(h_dir > 0 ? (i16)y0 - 1 - H_LEAD : (i16)y0 + h + H_LEAD, ht);
        fx_spawn(SPR_FX_IMPACT, 7, (i16)h_lane * 8, (i16)spark * 8, warn);
    }
    h_at = warn;
}

static void fire(void) {
    i16 x, y;
    i8 vx = 0, vy = 0;
    u8 speed = run_state.bosses_beaten >= 6 ? 3 : 2, slot;
    if (RUN_IS_EASY()) speed = 2;
    if (!h_axis) { x = (i16)h_from * 8 + 4; y = (i16)h_lane * 8 + 4; vx = (i8)(h_dir * speed); }
    else         { x = (i16)h_lane * 8 + 4; y = (i16)h_from * 8 + 4; vy = (i8)(h_dir * speed); }
    slot = boss_projectile_vector(x, y, vx, vy, 1, BOSS_SHOT_LANE, 0);
    if (slot != 0xFF) entities[slot].ai_data[5] = DOOM_HARASS_TAG;
}

void boss_doom_harass_tick(u8 elapsed, u8 left) BANKED {
    u8 easy = RUN_IS_EASY();
    u8 grace = easy ? 60 : H_GRACE, warn = easy ? 36 : H_WARN;
    if (h_at) {
        if (!--h_at) fire();
        return;
    }
    if (elapsed < grace || left < (u8)(warn + H_TAIL)) return;
    if (rng_mod8((u8)(elapsed - grace), period())) return;
    if (!boss_projectile_has_room(1)) return;
    open_lane(warn);
}

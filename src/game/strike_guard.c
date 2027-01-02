#pragma bank 62

// A at a puzzle switch is the ordinary strike (#2063). Carmelo, beta261, and
// recurring: with a Will tier stored, A beside a Prism Toggle orb or a Helio
// Vane fired the MAX, whose blades, spins and lanes skip those tiles, so the
// switch never flipped and the MAX was spent on nothing. will_fire_max asks
// here first: with a strikable target in the ordinary attack's reach it
// refuses, A falls through to the ordinary strike and the tier stays stored.
//
// The reach is generous on purpose (a missed MAX costs nothing, a missed
// switch is the bug): every hero's strike touches what is within STRIKE_NEAR
// px of them (Wolfkin's stab and sweep, a point-blank shot), and a ranged
// shot flies down its lane to the first wall.

#include <gb/gb.h>

#include "core/types.h"
#include "game/entity.h"
#include "game/player.h"
#include "game/prism_toggle.h"
#include "game/projectile.h"
#include "game/puzzle.h"
#include "game/room.h"
#include "render/tiles.h"

#define STRIKE_NEAR 24      // px round the hero's middle, each way
#define LANE_STEP   4       // px between samples down a ranged lane
#define LANE_LONG   160     // px: past a screen, the shot is long gone

// A tile the ordinary A strike flips: an orb of a live Prism Toggle, a Helio
// Vane, and, for a lightning shot (Sauran's), a Law switch or a phase plate.
static u8 target_at(i16 x, i16 y) {
    u8 t, tx, ty;
    if (x < 0 || y < 0 || x >= (i16)room_world_width
        || y >= (i16)room_world_height) return 0;
    t = room_tile_at_px(x, y);
    tx = (u8)(x >> 3);
    ty = (u8)(y >> 3);
    if (t == BGT_CRYSTAL)
        return room_puzzle_kind == PUZZLE_PRISM_TOGGLE && room_puzzle_locked
            && PRISM_IS_ORB(tx, ty);
    if (t == BGT_PILLAR) return room_puzzle_kind == PUZZLE_SUN_LATTICE;
    if (!(g_shot_element & 4)) return 0;
    if (t == BGT_SWITCH) return 1;
    return room_puzzle_kind == PUZZLE_PHASE_SWITCH && RUNE_IS_PLATE_TILE(t);
}

u8 will_strike_target_near(u8 dir) BANKED {
    i16 cx = (i16)player.x + 8, cy = (i16)player.y + 10, x, y;
    u8 k;
    // Nothing to strike here: the cheap common case, every press of a MAX.
    if (room_puzzle_kind != PUZZLE_PRISM_TOGGLE
        && room_puzzle_kind != PUZZLE_SUN_LATTICE && !(g_shot_element & 4))
        return 0;
    for (y = cy - STRIKE_NEAR; y <= cy + STRIKE_NEAR; y += 8)
        for (x = cx - STRIKE_NEAR; x <= cx + STRIKE_NEAR; x += 8)
            if (target_at(x, y)) return 1;
    // Wolfkin's A is the blade in his hand: the box above is its reach.
    if (player.class_id == 0) return 0;
    x = cx;
    y = cy;
    for (k = 0; k < LANE_LONG / LANE_STEP; ++k) {
        x += dir8_dx[dir] * LANE_STEP;
        y += dir8_dy[dir] * LANE_STEP;
        if (x < 0 || y < 0 || x >= (i16)room_world_width
            || y >= (i16)room_world_height) return 0;
        if (target_at(x, y)) return 1;
        if (room_tile_at_px(x, y) == BGT_WALL) return 0;
    }
    return 0;
}

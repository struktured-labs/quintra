#pragma bank 38
// Per-hero Spirit Convergence shapes (#214 gap 6). Bank 38: magic_conv.c's
// bank 32 sits near its 256-byte floor, so it only calls conv_shape_spawn.
//
// Every shape keeps the shipped burst: eight PROJ_SPIKE lanes, one frame,
// the same per-lane damage. All eight fire together so the per-sweep
// Colossus chord cap (combat.c) still bounds them; lanes spaced along one
// line would hit on later frames and get past it.
//   Wolfkin  ring: one lane per dir8 (the shipped burst)
//   Sauran   cross: two parallel lanes per cardinal, 8 px apart
//   Corvin   volley: four parallel lanes along the aim, two on each
//            neighbouring diagonal
//   Picsean  ring (the shatter already sets it apart)
//   Vespine  ring at 1.5x lane speed, same reach (two thirds the life)
// Off switch: CONV_SHAPES 0 gives every hero the ring.

#include <gb/gb.h>
#include "core/types.h"
#include "game/entity.h"
#include "game/player.h"
#include "game/projectile.h"
#include "game/room.h"
#include "game/conv_shape.h"
#include "content.h"

#define CONV_SHAPES 1

// Lane k: direction (dir8; Corvin's is relative to the aim) and its
// sideways offset in px, along the direction a quarter-turn clockwise.
static const u8 cross_dir[8] = { 0, 0, 2, 2, 4, 4, 6, 6 };
static const i8 cross_off[8] = { -4, 4, -4, 4, -4, 4, -4, 4 };
static const u8 volley_dir[8] = { 0, 0, 0, 0, 7, 7, 1, 1 };
static const i8 volley_off[8] = { -9, -3, 3, 9, -3, 3, -3, 3 };

u8 conv_shape_spawn(u8 k, u8 dmg) BANKED {
    u8 c = player.class_id;
    u8 d = k;
    i8 off = 0;
    u8 s;
    entity_t *e;
#if CONV_SHAPES
    if (c == 1) { d = cross_dir[k]; off = cross_off[k]; }
    else if (c == 2) {
        d = (u8)((volley_dir[k] + player_aim_dir) & 7);
        off = volley_off[k];
    }
#endif
    s = projectile_spawn_player(dir8_dx[d], dir8_dy[d], dmg, PROJ_SPIKE);
    if (s == 0xFF) return s;
    e = &entities[s];
#if CONV_SHAPES
    if (off) {
        u8 p = (u8)((d + 2) & 7);
        e->x = (ppos_t)(e->x + (i16)dir8_dx[p] * off);
        e->y = (ppos_t)(e->y + (i16)dir8_dy[p] * off);
    }
    if (c == 4) {
        e->vx = (i8)(e->vx + (e->vx >> 1));
        e->vy = (i8)(e->vy + (e->vy >> 1));
        e->state_timer = (u8)(((u16)e->state_timer * 2u + 2u) / 3u);
    }
#endif
    return s;
}

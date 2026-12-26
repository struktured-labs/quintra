#pragma bank 61
// Hero Clones (#1743, #1826): the state, where each copy decides to go, and
// the end. hero_clones_begin.c, _move.c, _art.c and _draw.c hold the rest.
#include <gb/gb.h>
#include "content.h"
#include "core/rng.h"
#include "core/types.h"
#include "game/entity.h"
#include "game/hero_clones.h"
#include "game/magic.h"
#include "game/player.h"
#include "game/powerup.h"
#include "game/room.h"
#include "render/tiles.h"

u8 hero_clones_n;
u8 hero_clones_x[HERO_CLONES_MAX], hero_clones_y[HERO_CLONES_MAX];
u8 hero_clones_dir[HERO_CLONES_MAX];
u8 hero_clones_cool[HERO_CLONES_MAX];
u8 hero_clones_room;
u8 hero_clones_clock;

// The monster each clone is after (entity slot), 0xFF none.
static u8 prey_of[HERO_CLONES_MAX];
// Places skipped because a wall was there: moves on the clone's spot.
u8 hero_clones_skip[HERO_CLONES_MAX];

static i16 to_x, to_y;      // from the thinking clone to its target
static u8 wide;             // half the target's width

// The nearest monster on screen no other clone is after, else the nearest;
// 0xFF when there is none. An immortal Bubble is no target (#226). Byte
// arithmetic: a room is at most 240 pixels wide, and the 16-bit distances
// cost ~2.5k clocks a monster.
static u8 seek(u8 i) {
    u8 j = 0, best = 0xFF, found = 0xFF, near = 0xFF, any = 0xFF, k;
    u8 cx = (u8)(hero_clones_x[i] + 8), cy = (u8)(hero_clones_y[i] + 8);
    entity_t *e;
    // A full search every fourth think; in between it stays on its prey.
    found = prey_of[i];
    if (found != 0xFF && ((u8)((hero_clones_clock >> 4) + i) & 3)) {
        e = &entities[found];
        if (e->type == ENT_ENEMY && (e->flags & EF_ACTIVE)
            && (e->flags & EF_ON_SCREEN)) goto at;
    }
    found = 0xFF;
    for (; (j = entity_next_of_type_far(j, ENT_ENEMY)) != 0xFF; ++j) {
        u8 d, v;
        e = &entities[j];
        if (!(e->flags & EF_ON_SCREEN) || ENEMY_IS_IMMORTAL_BUBBLE(e)) continue;
        v = (u8)e->x;
        d = v > cx ? (u8)(v - cx) : (u8)(cx - v);
        if (d >= best) continue;
        v = (u8)e->y;
        v = v > cy ? (u8)(v - cy) : (u8)(cy - v);
        if (v >= (u8)(best - d)) continue;
        d = (u8)(d + v);
        if (d < near) { near = d; any = j; }
        for (k = 0; k < hero_clones_n; ++k)
            if (k != i && prey_of[k] == j) break;
        if (k < hero_clones_n) continue;
        best = d;
        found = j;
    }
    if (found == 0xFF) found = any;
    prey_of[i] = found;
    if (found == 0xFF) return found;
    e = &entities[found];
at:
    wide = (u8)(e->hitbox >> 5);
    to_x = (i16)(e->x + wide - cx);
    to_y = (i16)(e->y + (u8)((e->hitbox & 0x0F) >> 1) - cy);
    return found;
}

// The dir8 heading nearest to (x, y).
static u8 heading(i16 x, i16 y) {
    i16 ax = x < 0 ? (i16)-x : x;
    i16 ay = y < 0 ? (i16)-y : y;
    if (ax > (i16)(ay << 1)) return x < 0 ? 6 : 2;
    if (ay > (i16)(ax << 1)) return y < 0 ? 0 : 4;
    if (x < 0) return y < 0 ? 7 : 5;
    return y < 0 ? 1 : 3;
}

// The heading a shot must take to touch the target, 0xFF when it would pass
// beside it or fall short.
static u8 aim(void) {
    u8 ax, ay, off, tol = (u8)(wide + 4), reach = HERO_CLONES_REACH_STEEL;
    if (to_x > 120 || to_x < -120 || to_y > 120 || to_y < -120) return 0xFF;
    ax = (u8)(to_x < 0 ? -to_x : to_x);
    ay = (u8)(to_y < 0 ? -to_y : to_y);
    if (!hero_clones_steel()) reach = HERO_CLONES_REACH;
    reach = (u8)(reach + wide);
    if (ax > reach || ay > reach) return 0xFF;
    if (ax < tol) return to_y < 0 ? 0 : 4;
    if (ay < tol) return to_x < 0 ? 6 : 2;
    // On a diagonal the miss is shared by both axes.
    off = ax > ay ? (u8)(ax - ay) : (u8)(ay - ax);
    if (off >= (u8)(tol + tol - 2)) return 0xFF;
    if (to_x < 0) return to_y < 0 ? 7 : 5;
    return to_y < 0 ? 1 : 3;
}

// A ring round the prey: every spot is in line with it, so a clone that has
// reached its own can fire. Three spots on from the last clone, and the ring
// turns one spot every 64 frames.
static const i8 ring_x[8] = {   0, 22, 30, 22,  0, -22, -30, -22 };
static const i8 ring_y[8] = { -30, -22, 0, 22, 30,  22,   0, -22 };
// With nothing to hunt: posts in a circle round the view. All move on to the
// next one together, so their ways never cross.
static const u8 post_x[HERO_CLONES_MAX] = { 72, 124, 108, 36, 20 };
static const u8 post_y[HERO_CLONES_MAX] = { 16,  48, 100, 100, 48 };

// 1 when a clone with a lower number stands on this one: (to_x, to_y) then
// leads away from it. The lower one stays and this one takes another spot,
// so a pair parts for good.
static u8 crowded(u8 i) {
    u8 k;
    for (k = 0; k < i; ++k) {
        i8 dx = (i8)(hero_clones_x[i] - hero_clones_x[k]);
        i8 dy = (i8)(hero_clones_y[i] - hero_clones_y[k]);
        if ((u8)(dx + 19) >= 39 || (u8)(dy + 19) >= 39) continue;
        to_x = dx;
        to_y = dy;
        ++hero_clones_skip[i];
        return 1;
    }
    return 0;
}

// Every 16 frames: take a monster of its own, go for a spot on the ring round
// it and shoot whenever the line is good. One time in sixteen it just bolts.
void hero_clones_think(u8 i) BANKED {
    u8 r = rng_next_u8();
    u8 dir, shot = 0xFF, k;
    i16 x, y;
    if (seek(i) != 0xFF) {
        shot = aim();
        if (shot != 0xFF && !hero_clones_cool[i]
            && (k = entity_free_slots()) > HERO_CLONES_SHOT_FLOOR) {
            hero_clones_fire(i, shot);
            hero_clones_cool[i] = k < HERO_CLONES_CROWD_FREE
                ? HERO_CLONES_COOL_CROWD : HERO_CLONES_COOL;
        }
        k = (u8)((u8)(i + i + i + (powerup_ticks >> 3) + hero_clones_skip[i]) & 7);
        x = (i16)(to_x + ring_x[k]);
        y = (i16)(to_y + ring_y[k]);
    } else {
        // Two seconds a post: long enough to walk to the next one.
        k = (u8)((powerup_ticks >> 4) + i);
        while (k >= HERO_CLONES_MAX) k -= HERO_CLONES_MAX;
        x = (i16)((i16)room_camera_x + post_x[k] - hero_clones_x[i]);
        y = (i16)((i16)room_camera_y + post_y[k] - hero_clones_y[i]);
    }
    if (!(r & 0x0F)) dir = (u8)(r >> 5);
    else if (crowded(i)) dir = (to_x | to_y) ? heading(to_x, to_y) : (u8)(i + i);
    else if ((u16)(x + 7) < 15 && (u16)(y + 7) < 15)
        // There: stand and face the prey.
        dir = (u8)((shot != 0xFF ? shot : hero_clones_dir[i] & 7)
            | HERO_CLONES_STAND);
    else dir = heading(x, y);
    hero_clones_dir[i] = dir;
}

void hero_clones_end(void) BANKED {
    u8 i;
    if (hero_clones_room == magic_room_serial)
        for (i = 0; i < hero_clones_n; ++i)
            if (entity_free_slots() > HERO_CLONES_SHOT_FLOOR)
                fx_spawn(SPR_FX_IMPACT, 3,
                    (i16)hero_clones_x[i] + 4, (i16)hero_clones_y[i] + 4, 12);
    hero_clones_n = 0;
}

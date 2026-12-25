#pragma bank 50
// Hero Clones (#1743): the state, where each copy decides to go, and the end.
// hero_clones_begin.c, _move.c and _draw.c hold the rest: no bank has room
// for all of it.
#include <gb/gb.h>
#include "content.h"
#include "core/rng.h"
#include "core/types.h"
#include "game/entity.h"
#include "game/hero_clones.h"
#include "game/magic.h"
#include "game/player.h"
#include "render/tiles.h"

u8 hero_clones_n;
u8 hero_clones_x[HERO_CLONES_MAX], hero_clones_y[HERO_CLONES_MAX];
u8 hero_clones_dir[HERO_CLONES_MAX];
u8 hero_clones_cool[HERO_CLONES_MAX];
u8 hero_clones_room;
u8 hero_clones_clock;

static i16 to_x, to_y;      // from the thinking clone to its target

static u16 reach(i16 x, i16 y) {
    if (x < 0) x = (i16)-x;
    if (y < 0) y = (i16)-y;
    return (u16)x + (u16)y;
}

// The nearest monster on screen; 0 when there is none. An
// immortal Bubble is no target (#226). Byte arithmetic: a room is at most 240
// pixels wide, and the 16-bit distances cost ~2.5k clocks a monster.
static u8 seek(u8 i) {
    u8 j = 0, best = 0xFF, found = 0xFF;
    u8 cx = (u8)(hero_clones_x[i] + 8), cy = (u8)(hero_clones_y[i] + 8);
    entity_t *e;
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
        best = (u8)(d + v);
        found = j;
    }
    if (found == 0xFF) return 0;
    e = &entities[found];
    to_x = (i16)(e->x + (u8)(e->hitbox >> 5) - cx);
    to_y = (i16)(e->y + (u8)((e->hitbox & 0x0F) >> 1) - cy);
    return 1;
}

// The dir8 heading nearest to (to_x, to_y).
static u8 heading(void) {
    i16 ax = to_x < 0 ? (i16)-to_x : to_x;
    i16 ay = to_y < 0 ? (i16)-to_y : to_y;
    if (ax > (i16)(ay << 1)) return to_x < 0 ? 6 : 2;
    if (ay > (i16)(ax << 1)) return to_y < 0 ? 0 : 4;
    if (to_x < 0) return to_y < 0 ? 7 : 5;
    return to_y < 0 ? 1 : 3;
}

// Every 16 frames: mostly go for the nearest monster, one time in four just
// bolt somewhere. With nothing to hunt, drift back towards the hero.
void hero_clones_think(u8 i) BANKED {
    u8 r = rng_next_u8();
    u8 dir, prey = seek(i);
    u16 d;
    if (!prey) {
        to_x = (i16)player.x - hero_clones_x[i];
        to_y = (i16)player.y - hero_clones_y[i];
    }
    d = reach(to_x, to_y);
    dir = heading();
    if (prey && !hero_clones_cool[i] && d < 72
        && entity_free_slots() > HERO_CLONES_SHOT_FLOOR) {
        // How far the shot would pass from the target's middle.
        i16 miss = (dir & 1) ? (i16)reach(to_x, 0) - (i16)reach(0, to_y)
            : (dir & 2) ? to_y : to_x;
        if (reach(miss, 0) < 12) {
            hero_clones_fire(i, dir);
            hero_clones_cool[i] = (u8)(10 + (r & 7));
        }
    }
    if ((r & 0xC0) == 0 || (!prey && d < 40)) dir = (u8)((r >> 1) & 7);
    else if (prey && d < 20) dir = (u8)((dir + 2) & 7);     // circle it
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

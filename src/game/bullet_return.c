#pragma bank 59   /* pinned: see bullet_kit.h for the kit's banks */
// A batted pearl's flight home (#1766, bullet_bat.c), once a pass while one
// is out: at the Colossus, else at the last enemy up.
#include <gb/gb.h>

#include "game/bullet_kit.h"
#include "render/large_boss.h"

static u8 bat_x, bat_y, bat_i;

// One axis of the flight back, up to 3 px toward `to`. Arenas are under
// 256 px (kit_ready), so bytes are enough.
static i8 bat_step(u8 at, u8 to) {
    u8 d;
    if (to >= at) { d = (u8)(to - at); return d > 3u ? 3 : (i8)d; }
    d = (u8)(at - to);
    return d > 3u ? -3 : (i8)-(i8)d;
}

static void fly(entity_t *e) {
    if (!bat_x || !--e->state_timer) { entity_kill(bat_i); return; }
    e->vx = bat_step((u8)e->x, bat_x);
    e->vy = bat_step((u8)e->y, bat_y);
    e->x += e->vx;
    e->y += e->vy;
    if (!(e->state_timer & 3u)) e->sprite_tile ^= 4;
    e->ai_data[7] = entity_anim_counter;    // entity_update.c skips it
}

void kit_bat_fly(void) BANKED {
    entity_t *e;
    bat_x = 0;
    for (bat_i = 0, e = entities; bat_i < MAX_ENTITIES; ++bat_i, ++e)
        if (bat_i == large_boss_index
            || (large_boss_index >= MAX_ENTITIES && e->type == ENT_ENEMY)) {
            bat_x = (u8)e->x;
            bat_y = (u8)e->y;
        }
    for (bat_i = 0, e = entities; bat_i < MAX_ENTITIES; ++bat_i, ++e)
        if (e->type == ENT_PROJECTILE && e->ai_data[6] == KIT_BATTED) fly(e);
}

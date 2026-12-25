#pragma bank 34   /* pinned: see bullet_kit.h for the kit's banks */
// The bullet kit in ordinary rooms (#1766, step 1: Shadow Keep only). An
// enemy's shot brings a shard on each side of its line to the hero, so every
// shooter there throws a three-way fan. One pair a pass: a ring of eight
// stays readable. Easy keeps its single shots.
//
// Ordinary monsters only: bodies the room was built with, in a room that is no
// mini-boss's or Colossus's. A Warden's volley is authored shot by shot, and a
// wave, split or summoned body keeps its single shots.
#include <gb/gb.h>

#include "game/bullet_kit.h"
#include "game/procgen.h"
#include "game/run_state.h"

static u8 echo_pass;

void kit_echo(u8 idx, u8 actor) BANKED {
    entity_t *e = &entities[idx];
    u8 x, y, a;
    if (echo_pass == entity_update_pass || RUN_IS_EASY() || run_state.world_mode
        || procgen_current_room_is_boss
        || !(entities[actor].flags & EF_ROOM_BODY)
        || run_state_is_miniboss() || !kit_ready()) return;
    echo_pass = entity_update_pass;
    x = (u8)(e->x + 3);
    y = (u8)(e->y + 3);
    kit_damage = e->damage;
    a = kit_aim(x, y);
    kit_shot(x, y, (u8)(a + 29u), KIT_SHARD);
    kit_shot(x, y, (u8)(a + 3u), KIT_SHARD);
}

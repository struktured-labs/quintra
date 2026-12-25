#pragma bank 8   /* pinned: see bullet_kit.h for the kit's banks */
// The bullet kit's pearl (#1766): a slow 16x16 ring that any hero bats back
// with a well-timed A, whatever the weapon. A press swings for KIT_BAT_SWING
// passes and then rests, so holding A never bats and mashing often misses.
// It costs nothing while no pearl is out (kit_pearls).
#include <gb/gb.h>

#include "audio/sfx.h"
#include "game/bullet_kit.h"
#include "game/combat.h"
#include "game/player.h"
#include "game/run_state.h"
#include "game/status.h"
#include "input/input.h"
#include "render/large_boss.h"
#include "render/tiles.h"

u8 kit_pearls;                   // passes left to look for one
static u8 bat_swing, bat_rest, bat_x, bat_y, bat_i, bat_reach;

void kit_bat(u8 i) BANKED {
    entity_t *e = &entities[i];
    e->flags |= EF_PLAYER_PROJ;
    e->ai_data[6] = KIT_BATTED;
    e->ai_data[3] = 0;           // no PROJ_FLAG
    e->ai_data[1] = 3;           // a skipped boss spiral still; no weakness counts
    e->damage = KIT_BAT_DAMAGE;
    e->state_timer = 90;
    e->palette = 0x0D;           // gold: it is the hero's now
    kit_pearls = 8;
    fx_spawn(SPR_FX_IMPACT, 5, (i16)e->x + 4, (i16)e->y + 4, 8);
    if (g_hitstop < 3) g_hitstop = 3;
    sfx_play(SFX_WEAK);
}

// One axis of the flight back, up to 3 px toward `to`. Arenas are under
// 256 px (kit_ready), so bytes are enough.
static i8 bat_step(u8 at, u8 to) {
    u8 d;
    if (to >= at) { d = (u8)(to - at); return d > 3u ? 3 : (i8)d; }
    d = (u8)(at - to);
    return d > 3u ? -3 : (i8)-(i8)d;
}

// Is e within reach of the hero? Centre to centre:
// the hero's centre is (8, 12) into the sprite, the pearl's (8, 8).
static u8 bat_near(const entity_t *e) {
    if ((u8)((u8)e->x + bat_reach - (u8)player.x) > (u8)(bat_reach << 1)) return 0;
    return (u8)((u8)e->y + bat_reach - 4u - (u8)player.y) <= (u8)(bat_reach << 1);
}

static void bat_one(entity_t *e) {
    if (e->ai_data[6] == KIT_MARKER) {
        if (e->state != KIT_PEARL || (e->flags & EF_PLAYER_PROJ)) return;
        e->palette = 0x0A;
        if (!bat_near(e)) return;
        // Near enough: it flashes, so the moment can be seen.
        if (entity_anim_counter & 2) e->palette = 0x0D;
        if (bat_swing) kit_bat(bat_i);
    } else if (e->ai_data[6] == KIT_BATTED) {
        kit_pearls = 8;
        if (!bat_x || !--e->state_timer) { entity_kill(bat_i); return; }
        e->vx = bat_step((u8)e->x, bat_x);
        e->vy = bat_step((u8)e->y, bat_y);
        e->x += e->vx;
        e->y += e->vy;
        if (!(e->state_timer & 3u)) e->sprite_tile ^= 4;
        e->ai_data[7] = entity_anim_counter;    // entity_update.c skips it
    }
}

void kit_bat_tick(void) BANKED {
    entity_t *e;
    bat_reach = RUN_IS_EASY() ? KIT_BAT_REACH_EASY : KIT_BAT_REACH;
    kit_pearls--;
    if (bat_rest) bat_rest--;
    else if ((input_pressed & J_A) && !(input_keys & J_B) && !STATUS_PLAYER_MUTED()) {
        bat_rest = KIT_BAT_REST;
        bat_swing = KIT_BAT_SWING;
    }
    // A returned pearl flies at the Colossus, else at the last enemy up.
    bat_x = 0;
    for (bat_i = 0, e = entities; bat_i < MAX_ENTITIES; ++bat_i, ++e)
        if (bat_i == large_boss_index
            || (large_boss_index >= MAX_ENTITIES && e->type == ENT_ENEMY)) {
            bat_x = (u8)e->x;
            bat_y = (u8)e->y;
        }
    for (bat_i = 0, e = entities; bat_i < MAX_ENTITIES; ++bat_i, ++e)
        if (e->type == ENT_PROJECTILE) bat_one(e);
    if (bat_swing) bat_swing--;
}

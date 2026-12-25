#pragma bank 58   /* pinned: see bullet_kit.h for the kit's banks */
// The bullet kit's pearl (#1766): a slow 16x16 ring that any hero bats back
// with a well-timed A, whatever the weapon. A press swings for KIT_BAT_SWING
// passes and then rests, so holding A never bats and mashing often misses.
// It costs nothing while no pearl is out (kit_pearls).
#include <gb/gb.h>

#include "game/bullet_kit.h"
#include "game/player.h"
#include "game/run_state.h"
#include "game/status.h"
#include "input/input.h"

u8 kit_pearls;                   // passes left to look for one
static u8 bat_swing, bat_rest, bat_i, bat_reach;

// Is e within reach of the hero? Centre to centre:
// the hero's centre is (8, 12) into the sprite, the pearl's (8, 8).
static u8 bat_near(const entity_t *e) {
    if ((u8)((u8)e->x + bat_reach - (u8)player.x) > (u8)(bat_reach << 1)) return 0;
    return (u8)((u8)e->y + bat_reach - 4u - (u8)player.y) <= (u8)(bat_reach << 1);
}

void kit_bat_tick(void) BANKED {
    entity_t *e;
    u8 back = 0;
    bat_reach = RUN_IS_EASY() ? KIT_BAT_REACH_EASY : KIT_BAT_REACH;
    kit_pearls--;
    if (bat_rest) bat_rest--;
    else if ((input_pressed & J_A) && !(input_keys & J_B) && !STATUS_PLAYER_MUTED()) {
        bat_rest = KIT_BAT_REST;
        bat_swing = KIT_BAT_SWING;
    }
    for (bat_i = 0, e = entities; bat_i < MAX_ENTITIES; ++bat_i, ++e) {
        if (e->type != ENT_PROJECTILE) continue;
        if (e->ai_data[6] == KIT_BATTED) back = 1;
        if (e->ai_data[6] != KIT_MARKER || e->state != KIT_PEARL
            || (e->flags & EF_PLAYER_PROJ)) continue;
        e->palette = 0x0A;
        if (!bat_near(e)) continue;
        // Near enough: it flashes, so the moment can be seen.
        if (entity_anim_counter & 2) e->palette = 0x0D;
        if (bat_swing) { kit_bat(bat_i); back = 1; }
    }
    if (bat_swing) bat_swing--;
    if (back) { kit_pearls = 8; kit_bat_fly(); }
}

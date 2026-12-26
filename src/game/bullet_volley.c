#pragma bank 59   /* pinned: see bullet_kit.h for the kit's banks */
// The room volley (#1766): every few seconds one of an ordinary room's
// monsters, whatever it is, sparks and half a second later throws its stage's
// pattern. Most monsters shoot rarely or not at all, so bullets that follow
// their shots (bullet_stage.c) could not fill a room on their own.
//
// The same rules hold (kit_joins): Normal, the room's own monsters, no puzzle,
// mini-boss or Colossus. Every pattern is a fan of an even count, so the line
// to the hero is a gap with a bullet on each side: standing still is safe only
// until the next one, and the lanes beside it are open too. (kit_ring's closed
// rings leave 50 to 80 degrees there: nobody had to move.)
#include <gb/gb.h>

#include "game/bullet_kit.h"
#include "game/magic.h"
#include "game/procgen.h"
#include "game/puzzle.h"
#include "game/run_state.h"

// {beats between volleys, step, n, style} by stage. A beat is 32 passes.
static const u8 volleys[36] = {
    14, 6, 2, KIT_DIAMOND,                   // Crystal: two gems, one each side
    12, 5, 4, KIT_STAR,                      // Verdant: a slow puff of pollen
    10, 4, 6, KIT_BOLT | KIT_PETAL,          // Ember: sparks at two speeds
    10, 4, 6, KIT_DIAMOND,                   // Frost: a sheet of hail
     9, 3, 6, KIT_STAR | KIT_PETAL,          // Mire: a spore cloud
     8, 3, 6, KIT_SHARD,                     // Shadow: a fan of crescents
     8, 3, 10, KIT_STAR,                     // Golden: a sunburst
     7, 3, 8, KIT_BLADE | KIT_PETAL,         // Bloodmoon: blades in two waves
     6, 2, 14, KIT_SHARD | KIT_PETAL         // Void: a layered fan
};
#define ARRIVE 4u                // beats of peace in a new room

u8 kit_caster;                   // 1 + the slot that sparked, 0 none (tests)
u8 kit_wait;
u8 kit_clock;                    // entity_anim_counter at the last beat
static u8 room_seen;

void kit_volley(void) BANKED {
    const u8 *r = volleys + (u8)(run_state.bosses_beaten << 2);
    entity_t *e;
    u8 x, y, i = kit_caster;
    kit_clock = entity_anim_counter;
    // Where nobody may throw, do not go looking for who (kit_own asks again).
    if (run_state.bosses_beaten >= 9 || procgen_current_room_is_boss
        || room_puzzle_kind != PUZZLE_NONE || RUN_IS_EASY()
        || run_state.world_mode) return;
    kit_caster = 0;
    if (room_seen != magic_room_serial) {
        room_seen = magic_room_serial;
        kit_wait = ARRIVE;
    } else if (i) {
        if (!kit_casts(--i)) return;
        e = &entities[i];
        x = (u8)(e->x + (e->hitbox >> 5));
        y = (u8)(e->y + ((e->hitbox & 15u) >> 1));
        kit_damage = (u8)((e->damage + 1u) >> 1);
        kit_ring(x, y, kit_aim(x, y), r[1], r[2], r[3]);
    } else if (kit_wait) kit_wait--;
    else if ((kit_caster = kit_pick())) kit_wait = r[0];
}

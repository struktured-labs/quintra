#pragma bank 24
// The Ember Crucible (#325). See crux_room.h for the room's contract. This
// file owns entry and reset. The layout and the one painter that turns
// puzzle state into tiles are in crux_map.c; the per-frame rules are in
// crux_tick.c. Three banks, because no single bank has the room.
//
// All state is WRAM rebuilt on room entry; the only persistent bit is the
// Rime chamber's solved bit, which is per dungeon and free in Ember Depths.

#include <gb/gb.h>

#include "audio/sfx.h"
#include "core/types.h"
#include "game/crux_room.h"
#include "game/dungeon_director.h"
#include "game/entity.h"
#include "game/player.h"
#include "game/procgen.h"
#include "game/rime_room.h"
#include "game/room.h"
#include "game/run_state.h"
#include "render/tiles.h"

extern u8 new_monsters_in_room;

u8 crux_phase;
u8 crux_gates;
u8 crux_fight;
u8 crux_done;
u8 crux_key;
u8 crux_kx, crux_ky;

#define WY(ly) ((u8)(CRUX_Y0 + (ly)))
#define PX(lx) ((u8)((u8)(CRUX_X0 + (lx)) << 3))
#define PY(ly) ((u8)(WY(ly) << 3))

static void restore(void) {
    crux_phase = 0;
    crux_gates = 0;
    crux_fight = 0;
    crux_done = 0;
    crux_key = (run_state.dungeon_puzzles & RUN_RIME_SOLVED_BIT) ? 2 : 0;
    rime_charge = 0;
    room_freeze_beats = 0;
    rime_jx = PX(CRUX_HOME_X);
    rime_jy = PY(CRUX_LANE_Y);
}

// The chamber owns every hostile in this room: procgen's pack is cleared on
// entry, and a reset clears whatever a plate or the key trap called up.
static void sweep(u8 pickups) {
    u8 i;
    for (i = 0; i < MAX_ENTITIES; ++i) {
        entity_t *e = &entities[i];
        if (!(e->flags & EF_ACTIVE)) continue;
        if (e->type == ENT_ENEMY
            || (e->type == ENT_PROJECTILE && !(e->flags & EF_PLAYER_PROJ))) {
            entity_kill(i);
            continue;
        }
        // Anything procgen left where the chamber now stands is set down on
        // the open trail beside the entrance instead of inside a wall.
        if (pickups && e->type == ENT_PICKUP
            && e->x + 8 >= (i16)(CRUX_X0 * 8 - 8)
            && e->y + 8 >= (i16)(CRUX_Y0 * 8)) {
            e->x = 72;
            e->y = (i16)(PY(CRUX_ENTRY_Y) - (i16)(i << 1));
        }
    }
}

u8 crux_prepare(void) BANKED {
    u8 y;
    if (!procgen_current_room_is_large || room_world_width < ROOM_WIDE_W_PX
        || room_world_height < ROOM_WIDE_H_PX) return 0;
    sweep(1);
    // A plain skirmish cell: no wave, hold or return ambush may add bodies
    // the chamber did not author.
    room_encounter_kind = ENCOUNTER_SKIRMISH;
    room_return_echo_kind = 0;
    restore();
    crux_paint(0);
    // A two-tile corridor from the entrance back to the central trail.
    // (World rows 27..28 lie in the streamed bottom strip.)
    for (y = CRUX_ENTRY_Y; y <= (u8)(CRUX_ENTRY_Y + 1); ++y)
        room_world_bottom[(u8)(WY(y) - ROOM_H)][CRUX_X0 - 1] = BGT_FLOOR;
    rime_jagger_hold = 0;
    rime_resets = 0;
    crux_kx = 0;
    rime_live = 2;
    new_monsters_in_room = 1;
    return 1;
}

void crux_reset(void) BANKED {
    sweep(0);
    restore();
    // Puzzle state only: HP, MP and run-long Pack charges are untouched.
    player.x = (i16)PX(1);
    player.y = (i16)PY(CRUX_ENTRY_Y);
    if (player.iframes < 45) player.iframes = 45;
    rime_jagger_hold = 30;
    rime_resets++;
    crux_paint(1);
    sfx_play(SFX_PORTAL);
    room_shake(1, 10);
}

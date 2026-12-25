#pragma bank 59   /* pinned: see bullet_kit.h for the kit's banks */
// Which shots bring company in an ordinary room (#1766; the table is
// bullet_stage.c's). Ordinary monsters' only: bodies the room was built with,
// in a room that is no mini-boss's, Colossus's or puzzle's. A Warden's volley
// is authored shot by shot, a puzzle asks for the player's attention, and a
// wave, split or summoned body keeps its single shots. Never on Easy.
#include <gb/gb.h>

#include "game/bullet_kit.h"
#include "game/procgen.h"
#include "game/puzzle.h"
#include "game/run_state.h"

static u8 join_pass;             // one shot a pass: a ring brings one set

// May this body throw patterns here at all?
u8 kit_own(u8 actor) BANKED {
    return !(RUN_IS_EASY() || run_state.world_mode
        || procgen_current_room_is_boss || room_puzzle_kind != PUZZLE_NONE
        || !(entities[actor].flags & EF_ROOM_BODY)
        || run_state_is_miniboss() || !kit_ready());
}

u8 kit_joins(u8 actor) BANKED {
    if (join_pass == entity_update_pass || !kit_own(actor)) return 0;
    join_pass = entity_update_pass;
    return 1;
}

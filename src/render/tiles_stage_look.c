#pragma bank 41
// Per-stage dungeon terrain. Each dungeon draws its floor, wall, hidden bomb
// wall, door frame, pot and pushable block in its own shapes; the art and
// its writer live in the generated tiles_stage_look_gen.c (same bank), from
// tools/crates/quintra-assets/src/stage_looks.rs.
//
// tiles_load_dungeon_bg still uploads the shared atlas on every room entry
// (the Compass, the Riftwild and towns all rely on that), and
// room_load_dynamic_fx_identity then calls tiles_load_stage_look, which
// replaces the shared terrain with the stage's own. Towns and the Riftwild
// get the shared look back, so a streamed step out of a dungeon cannot carry
// its masonry into a village.
//
// A Colossus arena keeps its deliberately quiet floor plane: the floors are
// skipped there, and the door path restores them with tiles_load_stage_floor
// once the hero walks out.

#include <gb/gb.h>

#include "core/types.h"
#include "game/procgen.h"
#include "game/run_state.h"
#include "render/tiles.h"

#define STAGE_LOOK_SHARED 9

void stage_look_write(u8 look, u8 floors) BANKED;

// Look + 1 of the room last dressed; 0 means none yet (the shared look).
static u8 stage_look_plus1;

static u8 stage_look_arena(void) {
    if ((run_state.dungeon_puzzles & RUN_HEXA_SANCTUM_BIT)
        && run_state.bosses_beaten == BOSSES_TO_WIN)
        return 1;
    return (procgen_current_room_is_boss
        || run_state_is_boss_room()
        || run_state_was_cleared_boss()) ? 1 : 0;
}

void tiles_load_stage_look(u8 stage) BANKED {
    u8 look = STAGE_LOOK_SHARED;
    if (!run_state.world_mode && !RUN_ROOM_IS_TOWN(run_state.room_counter)) {
        tiles_load_stage_scenery(stage);
        look = (u8)(stage % 9);
    }
    stage_look_plus1 = (u8)(look + 1);
    stage_look_write(look, stage_look_arena() ? 0 : 1);
}

void tiles_load_stage_floor(void) BANKED {
    stage_look_write(stage_look_plus1 ? (u8)(stage_look_plus1 - 1)
                                      : STAGE_LOOK_SHARED, 1);
}

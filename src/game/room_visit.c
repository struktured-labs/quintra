#pragma bank 57
// The visit record (#1819). A room is built from the run state as the hero
// walks in, and the build changes that state: it marks the cell visited and
// spends the return surprise it chose. The suspend save is written after it,
// so CONTINUE, which builds the room again, used to meet a first visit as a
// return leg: a Reaper hunt in place of the pack the hero had just seen.
//
// The build now notes what it saw in the spare bits of chart_flags, and a
// build that follows sram_load_run reads the note instead of the changed
// state. A door entry always starts a new record. No bit draws or skips a
// random number.

#include "core/types.h"
#include "game/dungeon_director.h"
#include "game/entity.h"
#include "game/run_state.h"

// Sets RUN_VISIT_FRESH_BIT for the build. On CONTINUE the record stands, but
// a room cleared since is the return leg it would be through a door: no
// first-visit directive, and no pack.
void room_visit_open(void) BANKED {
    u8 f = run_state.chart_flags;
    if (f & RUN_VISIT_RESUME_BIT) {
        if (f & RUN_VISIT_CLEARED_BIT) f &= (u8)~RUN_VISIT_FRESH_BIT;
    } else {
        f &= RUN_CHART_ACTIVE_BIT;
        if (!run_state.world_mode && !RUN_ROOM_IS_TOWN(run_state.room_counter)
            && !run_state_dungeon_cell_visited(run_state_dungeon_cell()))
            f |= RUN_VISIT_FRESH_BIT;
        room_return_echo_kind = 0;      // dens and caves never reset it
        if (room_respawn_bypass) {
            // The Vault Hand's foyer refills whatever was cleared there.
            // Forget the old stamp, or a CONTINUE would empty it.
            u8 i;
            for (i = 0; i < ROOM_RESPAWN_SLOTS; ++i)
                if (run_state.room_clear_id[i] == run_state.room_counter
                    && (run_state.room_clear_tag[i] & 3u) == 1u)
                    run_state.room_clear_tag[i] = 0;
        }
    }
    run_state.chart_flags = f;
}

void room_visit_close(void) BANKED {
    u8 f = run_state.chart_flags;
    if (f & RUN_VISIT_RESUME_BIT) {
        // A cleared surprise is not in the respawn ring (it excludes them),
        // so its ordinary pack would stand here again.
        if ((f & RUN_VISIT_CLEARED_BIT) && (f & RUN_VISIT_ECHO_MASK))
            run_state_despawn_cooled_enemies(ROOM_RESPAWN_FULL);
        f &= (u8)~RUN_VISIT_RESUME_BIT;
    } else f |= (u8)(RUN_VISIT_KNOWN_BIT
        | (u8)(room_return_echo_kind << RUN_VISIT_ECHO_SHIFT));
    run_state.chart_flags = f;
}

u8 room_is_puzzle_cell(void) BANKED {
    u8 cell;
    if (run_state.world_mode) return 0;
    cell = run_state_dungeon_local();
    return (cell == run_state.mission_trial_cell
        || cell == run_state.mission_waystone_cell
        || cell == run_state.mission_deep_switch_cell
        || cell == run_state.mission_deep_gate_cell) ? 1 : 0;
}

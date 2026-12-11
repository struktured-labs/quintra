#pragma bank 35

#include "core/types.h"
#include "game/run_state.h"

// Room arrival marks the cell (or Riftwild screen) visited: once per room,
// so a far call is cheap. It moved out of ROM0 to make room for the 16x16
// specialist draw (#502); every caller is banked.
void run_state_mark_visited(void) BANKED {
    if (run_state.world_mode) {
        run_state_reveal_world_cell(run_state.world_screen);
        if (run_state.world_screen == RIFTWELL_WORLD_SCREEN)
            run_state.riftwild_flags |= RIFT_REGION_TRADER_FOUND_BIT;
    } else {
        u8 cell = run_state_dungeon_local();
        if (cell < 8)
            run_state.dungeon_visited |= (u8)(1u << cell);
        else if (cell < 16)
            run_state.dungeon_visited_hi |= (u8)(1u << (cell - 8));
        else if (cell < 24)
            run_state.dungeon_visited_xhi |= (u8)(1u << (cell - 16));
        else if (cell < MAX_DUNGEON_CELLS)
            run_state.dungeon_visited_xxhi |= (u8)(1u << (cell - 24));
        run_state_reveal_dungeon_cell(cell);
    }
}

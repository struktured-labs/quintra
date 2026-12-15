#include <stddef.h>

#include "core/types.h"
#include "game/run_state.h"

run_state_t run_state;

// Total screens include the boss arena. The opening dungeon now occupies
// twenty cells and the campaign grows toward a thirty-room Void dungeon.
// Villages own explicit counters 63 and 136 and never shorten the following
// dungeon by occupying a global modulo sequence.
static const u8 stage_start[BOSSES_TO_WIN] = {
    0, 20, 41, 64, 87, 111, 137, 163, 191
};
static const u8 stage_boss_room[BOSSES_TO_WIN] = {
    19, 40, 62, 86, 110, 135, 162, 190, 220
};

static u8 campaign_stage(u8 stage) {
    return (stage < BOSSES_TO_WIN) ? stage : (BOSSES_TO_WIN - 1);
}

u8 run_state_stage_start(u8 stage) {
    return stage_start[campaign_stage(stage)];
}

u8 run_state_boss_room(u8 stage) {
    return stage_boss_room[campaign_stage(stage)];
}

u8 run_state_dungeon_size(void) {
    u8 stage = campaign_stage(run_state.bosses_beaten);
    return (u8)(stage_boss_room[stage] - stage_start[stage] + 1);
}

u8 run_state_dungeon_local(void) {
    u8 start = run_state_stage_start(run_state.bosses_beaten);
    if (run_state.room_counter <= start) return 0;
    {
        u8 local = (u8)(run_state.room_counter - start);
        u8 last = (u8)(run_state_dungeon_size() - 1);
        return (local < last) ? local : last;
    }
}

u8 run_state_is_boss_room(void) {
    return (!run_state.world_mode
        && run_state.room_counter
            == run_state_boss_room(run_state.bosses_beaten)) ? 1 : 0;
}

u8 run_state_was_cleared_boss(void) {
    return (run_state.bosses_beaten
        && run_state.room_counter
            == run_state_boss_room((u8)(run_state.bosses_beaten - 1))) ? 1 : 0;
}

u8 run_state_is_sanctuary(void) {
    return (!run_state.world_mode
        && run_state.room_counter + 1
            == run_state_boss_room(run_state.bosses_beaten)) ? 1 : 0;
}

u8 run_state_dungeon_shop_cell(void) {
    u8 size = run_state_dungeon_size();
    return (size >= 3) ? (u8)(size - 3) : 0xFF;
}

u8 run_state_is_shop(void) {
    return (!run_state.world_mode && !run_state_is_boss_room()
        && run_state_dungeon_local() == run_state_dungeon_shop_cell()) ? 1 : 0;
}

u8 run_state_room_is_town(u8 room_counter) {
    return (room_counter == 63 || room_counter == 136) ? 1 : 0;
}

u16 run_state_enemies_killed_total(void) {
    return (u16)run_state.enemies_killed
        | ((u16)run_state.enemies_killed_hi << 8);
}

u8 run_state_dungeon_cell(void) {
    return run_state_dungeon_local();
}

// Bit `cell` of a 4-byte mask (cells 0..29). The seen bytes are spread
// through run_state (the suspend layout), so each mask is four offsets; one
// indexed read replaces four branches and keeps ~250 bytes of bank 0 free
// (report_budget.py's 384-byte reserve).
static const u8 cell_seen_at[4] = {
    offsetof(run_state_t, dungeon_seen),
    offsetof(run_state_t, dungeon_seen_hi),
    offsetof(run_state_t, dungeon_seen_xhi),
    offsetof(run_state_t, dungeon_seen_xxhi),
};
static const u8 cell_visited_at[4] = {
    offsetof(run_state_t, dungeon_visited),
    offsetof(run_state_t, dungeon_visited_hi),
    offsetof(run_state_t, dungeon_visited_xhi),
    offsetof(run_state_t, dungeon_visited_xxhi),
};

// The offsets are bytes: every mask byte sits in run_state's first 256.
typedef char cell_masks_fit_u8[(offsetof(run_state_t, dungeon_seen_xxhi) < 256
    && offsetof(run_state_t, dungeon_visited_xxhi) < 256) ? 1 : -1];

static u8 cell_bit(const u8 *at, u8 cell) {
    u8 mask;
    if (cell >= MAX_DUNGEON_CELLS) return 0;
    mask = ((const u8 *)&run_state)[at[cell >> 3]];
    return (u8)((mask >> (cell & 7)) & 1);
}

u8 run_state_dungeon_cell_seen(u8 cell) {
    return cell_bit(cell_seen_at, cell);
}

u8 run_state_dungeon_cell_visited(u8 cell) {
    return cell_bit(cell_visited_at, cell);
}

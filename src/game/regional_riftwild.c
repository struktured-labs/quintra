#pragma bank 24

#include <gb/gb.h>

#include "core/types.h"
#include "game/run_state.h"

// Each return resumes at the prior arch, then points toward a distant Warden
// whose victory wakes the next gate. The cave, vault, and older boss landmark
// remain optional territory around that mandatory expedition spine.
static const u8 regional_return_screen[3] = { 0, 8, 21 };
static const u8 regional_gate_screen[3] = { 8, 21, 34 };
static const u8 regional_guard_screen[3] = { 3, 17, 29 };
static const u8 regional_guard_bit[3] = {
    RIFT_REGION_GUARD_1_BIT,
    RIFT_REGION_GUARD_2_BIT,
    RIFT_REGION_GUARD_3_BIT,
};

static u8 current_region(void) {
    u8 cleared = run_state.bosses_beaten;
    if (!cleared) return 0;
    cleared--;
    if (cleared >= 6) return 2;
    if (cleared >= 3) return 1;
    return 0;
}

static u8 current_region_step(void) {
    u8 cleared = run_state.bosses_beaten;
    if (!cleared) return 0;
    cleared--;
    while (cleared >= DUNGEONS_PER_REGION)
        cleared = (u8)(cleared - DUNGEONS_PER_REGION);
    return cleared;
}

u8 run_state_world_cell_seen(u8 cell) BANKED {
    if (cell < 16)
        return (run_state.world_seen & (u16)(1u << cell)) ? 1 : 0;
    if (cell < 24)
        return (run_state.world_seen_hi & (u8)(1u << (cell - 16))) ? 1 : 0;
    if (cell < 32)
        return (run_state.world_seen_xhi & (u8)(1u << (cell - 24))) ? 1 : 0;
    if (cell < 36)
        return (run_state.world_seen_xxhi & (u8)(1u << (cell - 32))) ? 1 : 0;
    return 0;
}

void run_state_reveal_world_cell(u8 cell) BANKED {
    if (cell < 16) run_state.world_seen |= (u16)(1u << cell);
    else if (cell < 24)
        run_state.world_seen_hi |= (u8)(1u << (cell - 16));
    else if (cell < 32)
        run_state.world_seen_xhi |= (u8)(1u << (cell - 24));
    else if (cell < 36)
        run_state.world_seen_xxhi |= (u8)(1u << (cell - 32));
}

u8 run_state_riftwild_gate_screen(void) BANKED {
    return regional_gate_screen[current_region_step()];
}

// #1494: the field a post-boss crossing lands on, when its Riftwell waits
// there. The first crossing of a region lands on screen 0, beside the
// authored well on RIFTWELL_WORLD_SCREEN, so it has none of its own (0xFF).
// The second and third land seven or more screens from that well, past
// their Warden's road, with no town until the region's last dungeon.
u8 run_state_riftwild_arrival_screen(void) BANKED {
    u8 step = current_region_step();
    return step ? regional_return_screen[step] : 0xFF;
}

u8 run_state_riftwild_gate_active(u8 screen) BANKED {
    u8 step = current_region_step();
    return (screen == regional_gate_screen[step]
        && (run_state.riftwild_flags & regional_guard_bit[step])) ? 1 : 0;
}

u8 run_state_riftwild_guard_active(u8 screen) BANKED {
    u8 step = current_region_step();
    return (screen == regional_guard_screen[step]
        && !(run_state.riftwild_flags & regional_guard_bit[step])) ? 1 : 0;
}

u8 run_state_riftwild_guard_cleared(u8 screen) BANKED {
    u8 step;
    for (step = 0; step < 3; ++step)
        if (screen == regional_guard_screen[step])
            return (run_state.riftwild_flags & regional_guard_bit[step]) ? 1 : 0;
    return 0;
}

u8 run_state_riftwild_guard_gear(u8 screen) BANKED {
    if (screen == regional_guard_screen[0]) return 0;
    if (screen == regional_guard_screen[1]) return 1;
    if (screen == regional_guard_screen[2]) return 2;
    return 0xFF;
}

void run_state_riftwild_clear_guard(void) BANKED {
    u8 step = current_region_step();
    run_state.riftwild_flags |= regional_guard_bit[step];
}

void run_state_begin_world(void) BANKED {
    u8 region = current_region();
    u8 step = current_region_step();
    // A region's geography is a run fixture. Returning from its second or
    // third dungeon preserves explored paths and claimed landmarks; only a
    // genuine three-dungeon boundary generates a fresh expedition map.
    if (!(run_state.riftwild_flags & RIFT_REGION_READY_BIT)
        || run_state.riftwild_region != region) {
        run_state.riftwild_region = region;
        run_state.riftwild_flags = RIFT_REGION_READY_BIT;
        run_state.world_seen = 0;
        run_state.world_seen_hi = 0;
        run_state.world_seen_xhi = 0;
        run_state.world_seen_xxhi = 0;
        run_state.riftwild_shadow = 0;
        // A new region opens a new village. The previous market's sold
        // shelves (high nibble) must not follow into it.
        run_state.shop_bought &= 0x0F;
        run_state.shop_civic = 0;
        run_state.rift_caves = 0;   // a new region brings new caves
        run_state.stage_perks &= (u16)~RIFT_HIDDEN_MASK;   // a new ring
        run_state.powerup_shrines &= (u8)~RIFT_ROCK_B_MASK; // and new rocks
    }
    // Every dungeon exit returns to the remembered world. Hollow relic
    // claims remain regional, but a suspend or campaign transition never
    // resumes inside the more dangerous counterpart unexpectedly.
    // Den claims (bits 4..6) are regional too; they survive the trip.
    run_state.riftwild_shadow &= (u8)(RIFT_SHADOW_RELIC_MASK
        | RIFT_SHADOW_DEN_MASK);
    run_state.world_mode = 1;
    run_state.chart_flags = 0;  // the Chart ends with its dungeon (#283)
    run_state.world_screen = regional_return_screen[step];
    run_state.world_return_screen = 0;
    // #1494: one Riftwell drink per crossing, not per region. The well is
    // "the one fixed post-boss refuge in each Riftwild crossing" (pickup.c),
    // but its bit outlived the crossing: a hero who drank after stage 1 met
    // the stage-2 crossing's Orc fields with nothing, and 15 of 30 pilot
    // runs that beat Briar Crown died there. A Continue does not come
    // through here; only a boss clear (room.c) or the descent (victory.c).
    run_state.riftwild_flags &= (u8)~RIFT_REGION_WELL_USED_BIT;
    run_state_reveal_world_cell(run_state.world_screen);
    run_state.mission_ready = 0;
}

void run_state_begin_dungeon(void) BANKED {
    run_state.world_mode = 0;
    run_state.world_return_screen = TOWN_ARRIVAL;
    // Into a village or out of its gate, the world is the waking one (#1535).
    run_state.village_dusk &= (u8)~VILLAGE_DUSK_ACTIVE;
    // Town chart knowledge intentionally survives the doorway. The prior
    // chartwright wrote directly to dungeon_seen here, so its visible
    // blessing was silently erased during the transition.
    // A full queued route is a Chart (village or Wild); the Chartwright's
    // free two-room scout is not. The Compass names an active Chart (#283).
    run_state.chart_flags = ((run_state.next_dungeon_reveal
            & run_state.next_dungeon_reveal_hi
            & run_state.next_dungeon_reveal_xhi) == 0xFF
        && run_state.next_dungeon_reveal_xxhi == 0x3F)
        ? RUN_CHART_ACTIVE_BIT : 0;
    run_state.dungeon_seen = run_state.next_dungeon_reveal;
    run_state.dungeon_seen_hi = run_state.next_dungeon_reveal_hi;
    run_state.dungeon_seen_xhi = run_state.next_dungeon_reveal_xhi;
    run_state.dungeon_seen_xxhi = run_state.next_dungeon_reveal_xxhi;
    run_state.next_dungeon_reveal = 0;
    run_state.next_dungeon_reveal_hi = 0;
    run_state.next_dungeon_reveal_xhi = 0;
    run_state.next_dungeon_reveal_xxhi = 0;
    run_state.dungeon_puzzles = 0;
    run_state.bomb_walls_open = 0;
    run_state.shop_bought = 0;
    run_state.shop_civic = 0;
    run_state.secret_shop = 0;
    run_state.dungeon_phase = 0;
    run_state.secret_vault_looted = 0;
    run_state.return_echo_flags = 0;
    run_state.dungeon_visited = 0;
    run_state.dungeon_visited_hi = 0;
    run_state.dungeon_visited_xhi = 0;
    run_state.dungeon_visited_xxhi = 0;
    run_state.dungeon_law = 0;
    run_state.mission_ready = 0;
    run_state_ensure_dungeon_law();
}

void run_state_enter_from_world(void) BANKED {
    u8 next = (u8)(run_state.room_counter + 1);
    if (run_state_room_is_town(next)) {
        // The village before stages 4 and 7 is not the dungeon yet: a Chart
        // queued in the Riftwild must stay queued until the village's north
        // gate begins the dungeon, or that gate copies an empty queue over
        // it (#333). The rest of the begin transaction still runs here.
        u8 q0 = run_state.next_dungeon_reveal;
        u8 q1 = run_state.next_dungeon_reveal_hi;
        u8 q2 = run_state.next_dungeon_reveal_xhi;
        u8 q3 = run_state.next_dungeon_reveal_xxhi;
        run_state_begin_dungeon();
        run_state.next_dungeon_reveal = q0;
        run_state.next_dungeon_reveal_hi = q1;
        run_state.next_dungeon_reveal_xhi = q2;
        run_state.next_dungeon_reveal_xxhi = q3;
        run_state.dungeon_seen = 0;
        run_state.dungeon_seen_hi = 0;
        run_state.dungeon_seen_xhi = 0;
        run_state.dungeon_seen_xxhi = 0;
        run_state.chart_flags = 0;
        run_state.room_counter = next;
        return;
    }
    run_state_begin_dungeon();
    run_state.room_counter = (u8)(run_state_stage_start(run_state.bosses_beaten)
        + run_state_dungeon_entry_cell());
    run_state_reveal_dungeon_cell(run_state_dungeon_entry_cell());
    // Town (and den-stair) arrivals into a dungeon foyer: play the stage
    // vignette once. The door/portal path reads this before falling through.
    {
        extern u8 vig_from_town;
        vig_from_town = 1;
    }
}


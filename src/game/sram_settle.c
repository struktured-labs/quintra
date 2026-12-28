#pragma bank 57
// The second half of sram_load_run(): cart RAM is closed and the record is in
// run_state and player. Old layouts are brought up to date here and the state
// that must not survive a suspend is reset. Moved out of bank 8, which was
// near its floor (#1834); it runs once, on CONTINUE.

#include <gb/gb.h>
#include "core/types.h"
#include "game/oath_arts.h"
#include "game/player.h"
#include "game/projectile.h"
#include "game/run_state.h"
#include "game/sram.h"
#include "game/status.h"
#include "game/warp_plan.h"
#include "game/will.h"
#include "game/will_levels.h"

#define LEGACY_RS_SIZE 20 // v0.17.47 and earlier, before visited-map fields
#define PRE_SIGIL_RS_SIZE 23 // v0.17.48-v0.17.51
#define PRE_DIFFICULTY_RS_SIZE 26 // v0.18.42 and earlier: implicit Normal
#define PRE_PUZZLE_RS_SIZE 27 // v0.18.52 and earlier: no dungeon puzzle state
#define PRE_WIDE_MAP_RS_SIZE 29 // v0.18.54 and earlier: six-cell topology
#define PRE_DEEP_MAP_RS_SIZE 31 // v0.18.58: 10..16-cell topology
#define PRE_MAZE_MAP_RS_SIZE 33 // v0.18.60-v0.18.61: 14..20-cell 5x4 topology
#define PRE_MISSION_RS_SIZE 37 // before generated dungeon mission roles
#define PRE_SHADOW_RS_SIZE 57 // before Waking/Hollow Riftwild state
#define PRE_VAULT_LOOT_RS_SIZE 94 // before hidden-vault loot bits (#443)
#define PRE_WAYGEAR_PL_SIZE 44 // Pack layout before permanent traversal gear
#define PRE_CURSE_PL_SIZE 46 // Waygear layout before appended run curses
#define PRE_MAXWILL_PL_SIZE 49 // layout before the max-Will cap and XP

void sram_migrate_run(u8 saved_rs) BANKED;

void sram_settle_run(u8 saved_rs, u8 saved_pl) BANKED {
    if (saved_rs == LEGACY_RS_SIZE) {
        run_state.dungeon_seen = 0;
        run_state.world_seen = 0;
        run_state_mark_visited();
    }
    if ((saved_rs == LEGACY_RS_SIZE
            || saved_rs == PRE_SIGIL_RS_SIZE
            || saved_rs == PRE_DIFFICULTY_RS_SIZE
            || saved_rs == PRE_PUZZLE_RS_SIZE
            || saved_rs == PRE_WIDE_MAP_RS_SIZE
            || saved_rs == PRE_MAZE_MAP_RS_SIZE
            || saved_rs == PRE_DEEP_MAP_RS_SIZE)
        && run_state.bosses_beaten < BOSSES_TO_WIN)
        sram_migrate_run(saved_rs);
    // A mid-fight suspend must not resume inside a half-resolved boss kill
    run_state.pending_unseal = 0;
    run_state.victory = 0;
    // The room is built again: as the hero walked in, if the record says how.
    if (run_state.chart_flags & RUN_VISIT_KNOWN_BIT)
        run_state.chart_flags |= RUN_VISIT_RESUME_BIT;
    if (saved_rs == PRE_MISSION_RS_SIZE) {
        // The former fixed room-one Trial occupied puzzle bit one. Preserve
        // its completion while moving the generated Trial to a stable bit.
        if (run_state.dungeon_puzzles & (u8)(1u << 1))
            run_state.dungeon_puzzles |= RUN_TRIAL_BIT;
        run_state.mission_ready = 0;
    }
    run_state_ensure_dungeon_law();
    // Legal selections are 0..bosses_beaten (Shard Wake plus one art per
    // Colossus), the bound oath_arts.c's unlocked_count() uses. A `>=
    // bosses_beaten` test here reset the newest art on Continue (#320).
    if (player.active_oath >= OATH_ART_COUNT
        || (player.active_oath > run_state.bosses_beaten
            && player.active_oath > run_state.warp.paid))
        player.active_oath = 0;
    if (saved_pl <= PRE_WAYGEAR_PL_SIZE) {
        player.waygear_owned = 0;
        player.waygear_equipped = 0xFF;
    }
    if (saved_pl <= PRE_CURSE_PL_SIZE) {
        player.curse_flags = 0;
        player.curse_rooms = 0;
    }
    if (saved_rs <= PRE_SHADOW_RS_SIZE)
        run_state.riftwild_shadow = 0;
    // #443: older suspends treated every opened hidden mouth as looted.
    // Keep that, so a mid-dungeon save cannot restock an emptied vault.
    if (saved_rs <= PRE_VAULT_LOOT_RS_SIZE)
        run_state.secret_vault_looted = (u8)((run_state.dungeon_phase
            & RUN_HIDDEN_SECRET_MASK) >> 3);
    // Temporary room conditions are deliberately not suspend ABI. A loaded
    // run resumes cleanly rather than inheriting stale WRAM from the title.
    status_reset_all();
    will_charge_fraction = 0;
    if (saved_pl <= 48) {
        if (player.will_charge >= 180) {
            player.will_level = 1;
            player.will_charge = 0;
        } else player.will_charge >>= 1;
    }
    if (player.will_level > WILL_LEVEL_CAP)
        player.will_level = WILL_LEVEL_CAP;
    if (player.will_level >= WILL_LEVEL_CAP) player.will_charge = WILL_MAX;
    else if (player.will_charge >= WILL_NEXT_MAX) player.will_charge = 0;
    // A suspend from before max-Will levels resumes at L1 with no XP.
    if (saved_pl <= PRE_MAXWILL_PL_SIZE) {
        player.maxwill_level = 1;
        player.maxwill_xp = 0;
    }
    will_levels_on_load();
    // Key items left the Pack (#302). An older suspend still has the B
    // tools in slots: lift them out so they are owned and the slots free.
    {
        u8 k;
        for (k = 0; k < INVENTORY_SLOTS; ++k) {
            if (!ITEM_IS_KEY(player.inventory[k])) continue;
            player.waygear_owned |= KEY_ITEM_BIT(player.inventory[k]);
            player.inventory[k] = 0xFF;
        }
    }
    projectile_sync_player_relics();
    warp_plan_loaded();   // #1926
}

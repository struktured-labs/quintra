#pragma bank 8
// Suspend-save in battery SRAM bank 0 (cart 0x1B = MBC5+RAM+BAT, 32KB).
// Layout: magic "QS" | version | 2 payload lengths | run_state bytes |
// player bytes | 8-bit checksum. RAM is enabled only around accesses —
// leaving it disabled write-protects the battery SRAM between saves.
//
// Home code: touched from title (banked) and room (banked); SRAM at
// 0xA000 is reachable regardless of the current ROM bank.

#include <gb/gb.h>

#include "core/types.h"
#include "game/oath_arts.h"
#include "game/player.h"
#include "game/projectile.h"
#include "game/run_state.h"
#include "game/sram.h"
#include "game/status.h"
#include "game/will.h"
#include "game/will_levels.h"

#define SRAM_BASE     ((volatile u8 *)0xA000)
#define SAVE_VERSION  1
#define HDR_SIZE      5   // 'Q' 'S' version len_rs len_pl
#define LEGACY_RS_SIZE 20 // v0.17.47 and earlier, before visited-map fields
#define PRE_SIGIL_RS_SIZE 23 // v0.17.48-v0.17.51
#define PRE_DIFFICULTY_RS_SIZE 26 // v0.18.42 and earlier: implicit Normal
#define PRE_PUZZLE_RS_SIZE 27 // v0.18.52 and earlier: no dungeon puzzle state
#define PRE_WIDE_MAP_RS_SIZE 29 // v0.18.54 and earlier: six-cell topology
#define PRE_DEEP_MAP_RS_SIZE 31 // v0.18.58: 10..16-cell topology
#define PRE_MAZE_MAP_RS_SIZE 33 // v0.18.60-v0.18.61: 14..20-cell 5x4 topology
#define PRE_WIDE_KILLS_RS_SIZE 35 // v0.18.62-v0.18.91: 8-bit kill total
#define PRE_DUNGEON_LAW_RS_SIZE 36 // before seeded dungeon-wide state
#define PRE_MISSION_RS_SIZE 37 // before generated dungeon mission roles
#define PRE_REGIONAL_RIFT_RS_SIZE 46 // before shared three-dungeon Riftwild
#define PRE_EXPANDED_RIFT_RS_SIZE 48 // 4x4 Riftwild before 36-field bitmap
#define PRE_COMPANION_RS_SIZE 51 // expanded Riftwild before Road Echo ASK timer
#define PRE_RETURN_ECHO_RS_SIZE 52 // before objective-leg return ambushes
#define PRE_VISITED_RS_SIZE 53 // return echoes before true-visit bitmaps
#define PRE_SHADOW_RS_SIZE 57 // before Waking/Hollow Riftwild state
#define PRE_SHOP_RS_SIZE 58   // before this-stage merchant stock bits
#define PRE_VIGNETTE_RS_SIZE 60 // before per-run vignette-seen bits
#define PRE_MERCHANT_RS_SIZE 62 // before secret-merchant bits
#define PRE_SHRINE_RS_SIZE 69 // before power-shrine claim bits
#define PRE_BOMB_WALL_RS_SIZE 70 // before bomb-only wall bits (#181)
#define PRE_RESPAWN_RS_SIZE 74 // before ordinary-room respawn ring
#define PRE_CHART_RS_SIZE 93 // before the Chart-active flag (#283)
#define PRE_VAULT_LOOT_RS_SIZE 94 // before hidden-vault loot bits (#443)
#define PRE_PERK_RS_SIZE 95 // before Farfold stage relic bits (#256)
#define PRE_WILL_PL_SIZE 42 // player layout before the appended Will meter
#define PRE_OATH_PL_SIZE 43 // Will-era player layout before Oath selection
#define PRE_WAYGEAR_PL_SIZE 44 // Pack layout before permanent traversal gear
#define PRE_CURSE_PL_SIZE 46 // Waygear layout before appended run curses
#define PRE_MAXWILL_PL_SIZE 49 // layout before the max-Will cap and XP

void sram_migrate_run(u8 saved_rs) BANKED;

static void sram_open(void)  {
    /* Pair with sram_write_open: keep VBlank off while cart RAM is unlocked. */
    disable_interrupts();
    ENABLE_RAM_MBC5;
    SWITCH_RAM_MBC5(0);
}
static void sram_close(void) {
    DISABLE_RAM_MBC5;
    enable_interrupts();
}

u8 sram_load_run(void) BANKED {
    u8 *rs = (u8 *)&run_state;
    u8 *pl = (u8 *)&player;
    u8 i, saved_rs, saved_pl;
    u16 off = HDR_SIZE;
    if (!sram_run_valid()) return 0;
    sram_open();
    saved_rs = SRAM_BASE[3];
    saved_pl = SRAM_BASE[4];
    for (i = 0; i < (u8)sizeof(run_state_t); ++i) rs[i] = 0;
    for (i = 0; i < saved_rs; ++i, ++off) rs[i] = SRAM_BASE[off];
    // Appended fields make suspend records forward-migratable without
    // shifting any historical player/debug offsets.
    for (i = 0; i < (u8)sizeof(player_state_t); ++i) pl[i] = 0;
    for (i = 0; i < saved_pl; ++i, ++off) pl[i] = SRAM_BASE[off];
    sram_close();
    // Checksum-valid garbage (#540): out-of-range records are refused and wiped.
    if (!sram_run_fields_ok()) return 0;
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
        || player.active_oath > run_state.bosses_beaten)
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
    return 1;
}

#pragma bank 26
// Moved from bank 10 with the attract demo SRAM gate (bank 10 hit its floor).

// Cold battery writes live with other utility transactions so the validator
// and migration reader retain emergency room in the dedicated SRAM bank.

#include <gb/gb.h>

#include "core/types.h"
#include "game/player.h"
#include "game/duel.h"
#include "game/run_state.h"
#include "game/sram.h"
#include "game/attract.h"
#include "game/boss_rush.h"
#include "game/riftwild_den.h"
#include "game/riftwild_hidden.h"
#include "game/secret_merchant.h"
#include "generated/classes.h"

#define SRAM_BASE    ((volatile u8 *)0xA000)
#define SAVE_VERSION 1
#define HDR_SIZE     5
#define LEGACY_RS_SIZE 20
#define PRE_SIGIL_RS_SIZE 23
#define PRE_DIFFICULTY_RS_SIZE 26
#define PRE_PUZZLE_RS_SIZE 27
#define PRE_WIDE_MAP_RS_SIZE 29
#define PRE_DEEP_MAP_RS_SIZE 31
#define PRE_MAZE_MAP_RS_SIZE 33
#define PRE_WIDE_KILLS_RS_SIZE 35
#define PRE_DUNGEON_LAW_RS_SIZE 36
#define PRE_MISSION_RS_SIZE 37
#define PRE_REGIONAL_RIFT_RS_SIZE 46
#define PRE_EXPANDED_RIFT_RS_SIZE 48
#define PRE_COMPANION_RS_SIZE 51
#define PRE_RETURN_ECHO_RS_SIZE 52
#define PRE_VISITED_RS_SIZE 53
#define PRE_SHADOW_RS_SIZE 57
#define PRE_SHOP_RS_SIZE 58
#define PRE_VIGNETTE_RS_SIZE 60
#define PRE_MERCHANT_RS_SIZE 62 // before secret-merchant bits
#define PRE_SHRINE_RS_SIZE 69 // before power-shrine claim bits
#define PRE_BOMB_WALL_RS_SIZE 70 // before bomb-only wall bits (#181)
#define PRE_RESPAWN_RS_SIZE 74 // before ordinary-room respawn ring
#define PRE_CHART_RS_SIZE 93 // before the Chart-active flag (#283)
#define PRE_VAULT_LOOT_RS_SIZE 94 // before hidden-vault loot bits (#443)
#define PRE_PERK_RS_SIZE 95 // before Farfold stage relic bits (#256)
#define PRE_DUSK_RS_SIZE 97 // before the Duskwild byte (#1535)
#define PRE_WARP_RS_SIZE 98 // before the rifts (#1926)
#define PRE_WILL_PL_SIZE 42
#define PRE_OATH_PL_SIZE 43
#define PRE_WAYGEAR_PL_SIZE 44
#define PRE_CURSE_PL_SIZE 46
#define PRE_TIER_PL_SIZE 48
#define PRE_MAXWILL_PL_SIZE 49
#define PRE_SOLMAR_PL_SIZE 52   // before Solmar's byte (#1302)

static void sram_write_open(void) {
    /* VBlank must not run while cart RAM is unlocked: the ISR clobbers
       registers holding the running checksum in save/validate loops. */
    disable_interrupts();
    ENABLE_RAM_MBC5;
    SWITCH_RAM_MBC5(0);
}

static void sram_write_close(void) {
    DISABLE_RAM_MBC5;
    enable_interrupts();
}

u8 sram_run_valid(void) BANKED {
    u8 ok = 0;
    sram_write_open();
    if (SRAM_BASE[0] == 'Q' && SRAM_BASE[1] == 'S'
        && SRAM_BASE[2] == SAVE_VERSION
        && (SRAM_BASE[3] == (u8)sizeof(run_state_t)
            || SRAM_BASE[3] == PRE_WARP_RS_SIZE
            || SRAM_BASE[3] == PRE_DUSK_RS_SIZE
            || SRAM_BASE[3] == PRE_PERK_RS_SIZE
            || SRAM_BASE[3] == PRE_VAULT_LOOT_RS_SIZE
            || SRAM_BASE[3] == PRE_CHART_RS_SIZE
            || SRAM_BASE[3] == PRE_SHOP_RS_SIZE
            || SRAM_BASE[3] == PRE_VIGNETTE_RS_SIZE
            || SRAM_BASE[3] == PRE_RESPAWN_RS_SIZE
            || SRAM_BASE[3] == PRE_BOMB_WALL_RS_SIZE
            || SRAM_BASE[3] == PRE_SHRINE_RS_SIZE
            || SRAM_BASE[3] == PRE_MERCHANT_RS_SIZE
            || SRAM_BASE[3] == PRE_SHADOW_RS_SIZE
            || SRAM_BASE[3] == PRE_VISITED_RS_SIZE
            || SRAM_BASE[3] == PRE_RETURN_ECHO_RS_SIZE
            || SRAM_BASE[3] == PRE_COMPANION_RS_SIZE
            || SRAM_BASE[3] == PRE_EXPANDED_RIFT_RS_SIZE
            || SRAM_BASE[3] == PRE_REGIONAL_RIFT_RS_SIZE
            || SRAM_BASE[3] == PRE_MISSION_RS_SIZE
            || SRAM_BASE[3] == PRE_DUNGEON_LAW_RS_SIZE
            || SRAM_BASE[3] == PRE_WIDE_KILLS_RS_SIZE
            || SRAM_BASE[3] == PRE_MAZE_MAP_RS_SIZE
            || SRAM_BASE[3] == PRE_DEEP_MAP_RS_SIZE
            || SRAM_BASE[3] == PRE_WIDE_MAP_RS_SIZE
            || SRAM_BASE[3] == PRE_PUZZLE_RS_SIZE
            || SRAM_BASE[3] == PRE_DIFFICULTY_RS_SIZE
            || SRAM_BASE[3] == PRE_SIGIL_RS_SIZE
            || SRAM_BASE[3] == LEGACY_RS_SIZE)
        && (SRAM_BASE[4] == (u8)sizeof(player_state_t)
            || SRAM_BASE[4] == PRE_SOLMAR_PL_SIZE
            || SRAM_BASE[4] == PRE_MAXWILL_PL_SIZE
            || SRAM_BASE[4] == PRE_TIER_PL_SIZE
            || SRAM_BASE[4] == PRE_CURSE_PL_SIZE
            || SRAM_BASE[4] == PRE_WAYGEAR_PL_SIZE
            || SRAM_BASE[4] == PRE_OATH_PL_SIZE
            || SRAM_BASE[4] == PRE_WILL_PL_SIZE)) {
        u8 n = (u8)(SRAM_BASE[3] + SRAM_BASE[4]);
        u8 sum = 0, i;
        for (i = 0; i < n; ++i) sum = (u8)(sum + SRAM_BASE[HDR_SIZE + i]);
        ok = (sum == SRAM_BASE[HDR_SIZE + n]) ? 1 : 0;
    }
    sram_write_close();
    return ok;
}

void sram_save_run(void) BANKED {
    const u8 *rs = (const u8 *)&run_state;
    const u8 *pl = (const u8 *)&player;
    u8 sum = 0, i;
    u16 off = HDR_SIZE;
    if (attract_demo || rush_active || duel_on) return;     // attract demos never touch the save
    sram_write_open();
    SRAM_BASE[0] = 'Q';
    SRAM_BASE[1] = 'S';
    SRAM_BASE[2] = SAVE_VERSION;
    SRAM_BASE[3] = (u8)sizeof(run_state_t);
    SRAM_BASE[4] = (u8)sizeof(player_state_t);
    for (i = 0; i < (u8)sizeof(run_state_t); ++i, ++off) {
        SRAM_BASE[off] = rs[i];
        sum = (u8)(sum + rs[i]);
    }
    for (i = 0; i < (u8)sizeof(player_state_t); ++i, ++off) {
        SRAM_BASE[off] = pl[i];
        sum = (u8)(sum + pl[i]);
    }
    SRAM_BASE[off] = sum;
    sram_write_close();
}

void sram_clear_run(void) BANKED {
    if (attract_demo || rush_active || duel_on) return;
    sram_write_open();
    SRAM_BASE[0] = 0x00;
    sram_write_close();
}

// Riftwild world_screen: fields 0..35 (vault stairs stay inside them), den d
// room r at 36 + d*4 + r, the secret merchant caves at 48..50, then the
// hidden mini dungeons at 51..59: the fairy ring 51..53 (#1274), secret
// rock A 54..56 and rock B 57..59 (#1278). Keep this in step with any new base.
#define SRAM_MAX_WORLD_SCREEN RIFT_HIDDEN_SCREEN_END
#if RIFT_DEN_SCREEN_BASE + RIFT_DEN_COUNT * 4 > SECRET_CAVE_SCREEN_BASE
#error "Riftwild den screens overlap the secret caves; widen SRAM_MAX_WORLD_SCREEN"
#endif
#if SECRET_CAVE_SCREEN_BASE + SECRET_CAVE_COUNT > RIFT_HIDDEN_SCREEN_BASE
#error "Riftwild caves overlap the fairy-ring rooms; widen SRAM_MAX_WORLD_SCREEN"
#endif
#if RIFT_HIDDEN_SCREEN_END != 60 || RIFT_HIDDEN_SCREEN_END > 63
#error "hidden dungeon screens must end at 60 and fit world_return_screen's 6 bits"
#endif

// The 8-bit additive checksum passes ~1 in 256 random corruptions and every
// compensating byte pair (#540). Fields that index tables or pick a world
// must be in range, or the record is garbage: refuse it rather than resume a
// wrong hero or an off-grid Riftwild screen. bosses_beaten is deliberately
// unchecked: the post-win descent wraps past nine.
u8 sram_run_fields_ok(void) BANKED {
    if (player.class_id >= N_CLASSES
            || (player.solmar & 0x70u) || (u8)(player.solmar & 0x07u) >= 5u
            || run_state.difficulty > DIFFICULTY_EASY
            || run_state.world_mode > 1
            || (run_state.world_mode
                && run_state.world_screen >= SRAM_MAX_WORLD_SCREEN)
            || player.hp == 0 || player.hp_max == 0) {
        sram_clear_run();
        return 0;
    }
    // HP above the cap is harmless for play (the HUD already clamps it), so
    // clamp instead of ending a permadeath run over one byte.
    if (player.hp > player.hp_max) player.hp = player.hp_max;
    return 1;
}

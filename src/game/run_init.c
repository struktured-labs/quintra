#pragma bank 10
// RUN_INIT — initializes run-level state from current entropy + player class
// then immediately transitions to ROOM.

#include <gb/gb.h>

#include "core/types.h"
#include "core/rng.h"
#include "game/wolfkin_max.h"
#include "game/class_select.h"
#include "game/loop.h"
#include "game/pickup.h"
#include "game/player.h"
#include "render/hud.h"
#include "game/room.h"
#include "game/run_init.h"
#include "game/run_state.h"
#include "game/sram.h"
#include "game/title.h"
#include "game/index_gear.h"
#include "game/attract.h"
#include "game/vignette.h"
#include "game/boss_rush.h"
#include "game/duel.h"

BANKREF(run_init_enter)

// A stage warp approximates the prior-Colossus reward curve used by the
// external deep-stage checkpoints. It deliberately grants no rare optional
// relics: this is a credible late-run baseline, not god mode (the tools and
// relics a real run would carry are index_gear.c's, #1925). Max HP comes
// from secrets (#1276): it models one heart container found a region, the
// first by the third stage (after 2, 5 and 8 cleared), as
// scripts/make_stage_states.py does.
static void apply_stage_warp_progression(u8 stage) {
    static const u8 rewards[3] = {
        ITEM_ID_POWER_STONE, ITEM_ID_SWIFT_FANG, ITEM_ID_BLOOD_SIGIL,
    };
    u8 i;
    for (i = 0; i < stage; ++i) {
        u8 item = rewards[i % 3];
        if (i == 1 || i == 4 || i == 7)
            player.hp_max = (u8)(player.hp_max + 2 > HP_CAP ? HP_CAP : player.hp_max + 2);
        player.inventory[i] = item;
        if (player.atk < 15) player.atk++;
        if (item == ITEM_ID_SWIFT_FANG && player.spd < PLAYER_SPD_MAX) player.spd++;
    }
    player.hp = player.hp_max;
    player.coins = (u16)(stage * 8u);
}

// The run's mode, and Easy's share of the hero player_init_from_class just
// made. Boss Rush deals its hero again on the build screen (#1727).
void run_init_difficulty(void) BANKED {
    run_state.difficulty = class_select_easy_mode
        ? DIFFICULTY_EASY : DIFFICULTY_NORMAL;
    // Easy exists to let a human reach and inspect late content quickly while
    // Normal remains the only balance target. Keep enemy rosters and patterns
    // intact; keep all health visible and make tester clears much faster.
    if (RUN_IS_EASY()) {
        if (player.hp_max < EASY_HP_MAX) player.hp_max = EASY_HP_MAX;
        player.hp = player.hp_max;
        player.atk = (u8)(player.atk + EASY_ATK_BONUS);
        player.def = (u8)(player.def + EASY_DEF_BONUS);
    }
}

void run_init_enter(void) {
    u32 seed = (u32)loop_frame_counter ^ 0xA5A5A5A5UL;
    duel_run_init();
    rng_seed(seed);
    run_state_init(seed ^ 0xDEADBEEFUL);
    run_state.warp.solved = run_state.warp.paid = 0;   // #1926 (bank 24 is full)
    run_init_difficulty();
    if (title_stage_warp < BOSSES_TO_WIN) {
        u8 stage = title_stage_warp;
        run_state.bosses_beaten = stage;
        run_state_place_at_entry();
        run_state.rooms_cleared = (u8)(stage * 4u);
        run_state.score = (u16)(stage * 750u);
        run_state.enemies_killed = (u8)(stage * 12u);
        run_state.rift_sigils = stage ? (u16)((1u << stage) - 1u) : 0;
        // RUN_STATE_INIT prepared the stage-zero law before the warp existed.
        // Force the selected stage to derive its own seeded law instead.
        run_state.dungeon_law = 0;
        run_state_ensure_dungeon_law();
        apply_stage_warp_progression(stage);
        // Not an attract demo: its keys were recorded without the gear.
        if (!attract_demo) index_gear_grant(stage);
    }
    sram_clear_run();   // a fresh run invalidates any suspend save
    // An attract demo can die (for example when stage pools change) and leave
    // death_timer armed. The title hands back cleanly, but the next New Game
    // would then count that leftover beat and jump to GAME OVER in the foyer.
    death_timer = 0;
    // Same for movement carry-over (#426): a demo can end mid-dash, and the
    // next run then lunged on its first frame (the next demo drifted off its
    // recording). Every run starts as at power-on.
    room_tap_dir = room_tap_age = room_dash_timer = room_dash_cd = 0;
    room_dash_dx = room_dash_dy = 0;
    wolfkin_max_mode = WOLFKIN_MAX_IDLE;   // no dive/whirlwind carry-over
    room_push_dir = room_push_timer = room_run_clock_fraction = 0;
    // Enemy patterns, slow/haste beats and rare-enemy phases key off this
    // free-running counter: start every run on the same beat.
    entity_anim_counter = 0;
    if (rush_active) rush_on_run_init();
}

void run_init_exit(void) {}

screen_id_t run_init_tick(u8 keys, u8 pressed) {
    keys;
    if (rush_active) return SCREEN_BOSS;   // Boss Rush loadout reveal
    if (index_gear_tick(pressed)) return SCREEN_SELF;   // the Rift Index's gear
    if (duel_on) return SCREEN_ROOM;
    // Foyer vignette or ROOM. Failure is mapped to SCREEN_ROOM in the callee
    // so this bank does not need a local compare.
    return vignette_on_run_start(run_state.bosses_beaten);
}

void run_init_draw(void) {}

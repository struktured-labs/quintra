#pragma bank 14
// Objective-leg return surprises are chosen only during room generation.
// The live wave/trap state machine remains in its tight director bank.

#include <gb/gb.h>

#include "core/types.h"
#include "game/riftwild_density.h"
#include "game/dungeon_director.h"
#include "game/entity.h"
#include "game/enemy_ai.h"
#include "game/player.h"
#include "game/reaper_cast.h"
#include "game/room.h"
#include "game/run_state.h"
#include "render/tiles.h"
#include "content.h"

u8 room_return_guard_ticks;

void dungeon_return_configure_target(u8 idx, u8 stage) BANKED {
    u16 hp = (RUN_IS_EASY() ? 96u : 144u) + (u16)stage * 8u;
    entities[idx].hp = hp > 224u ? 224 : (u8)hp;
    entities[idx].hitbox = 0xEE;
    entities[idx].ai_data[6] = entities[idx].hp;
    room_return_guard_ticks = 90;
    room_encounter_timer = 120;
}

u8 dungeon_return_hit_damage(u8 damage) BANKED {
    u8 cap = RUN_IS_EASY() ? 8 : 6;
    if (room_return_guard_ticks) return 0;
    room_return_guard_ticks = 12;
    return damage > cap ? cap : damage;
}

u8 dungeon_return_spawn_swarm(void) BANKED {
    // #284: four outer diagonals give the larger late-stage escort room.
    static const i8 dx[16] = { -4, 4, 0, 0, -4, 4, -4, 4, -6, 6, 0, 0,
        -6, 6, -6, 6 };
    static const i8 dy[16] = { 0, 0, -4, 4, -4, -4, 4, 4, 0, 0, -6, 6,
        -4, -4, 4, 4 };
    u8 i, made = 0;
    // #284: one more Hornet from stage 7 (Normal 6/6/7, Easy 4/4/5). The
    // escort is the expensive part of a hunt frame: two extra Hornets cost
    // about a fifth of the frame rate, so the ramp leans on the cast lanes.
    u8 limit = (u8)((RUN_IS_EASY() ? 4 : 6) + (reaper_stage_tier() >> 1));
    // #315: the Reaper hunt adds larger Facet Rams on top of the Hornets.
    // Their armour is open only from behind, so the stand-off spot has to
    // move; the hunt still ends when the Reaper falls.
    u8 total = (u8)(limit + (room_encounter_kind == ENCOUNTER_HUNT
        ? (RUN_IS_EASY() ? 1 : 2) : 0));
    i16 bx = entities[room_encounter_target].x >> 3;
    i16 by = entities[room_encounter_target].y >> 3;
    for (i = 0; i < 16 && made < total; ++i) {
        i16 tx = bx + dx[i], ty = by + dy[i];
        i16 px = tx * 8, py = ty * 8;
        i16 ax = px - player.x, ay = py - player.y;
        u8 idx;
        if (tx <= 0 || ty <= 0 || px + 15 >= room_world_width
            || py + 15 >= room_world_height) continue;
        if (ax < 0) ax = -ax;
        if (ay < 0) ay = -ay;
        if (ax < 32 && ay < 32) continue;
        if (!room_tile_walkable(room_tile_at_px(px, py))
            || !room_tile_walkable(room_tile_at_px(px + 15, py))
            || !room_tile_walkable(room_tile_at_px(px, py + 15))
            || !room_tile_walkable(room_tile_at_px(px + 15, py + 15))) continue;
        idx = enemy_spawn(made < limit ? ENEMY_HORNET : ENEMY_FACET_RAM,
            (u8)tx, (u8)ty);
        if (idx == 0xFF) break;
        if (made < limit) {
            entities[idx].hp = (u8)((RUN_IS_EASY() ? 2 : 3)
                + (run_state.bosses_beaten >> 1));
            entities[idx].palette = 4;
        }
        made++;
        fx_spawn(SPR_FX_IMPACT, 4, px, py, 18);
    }
    return made;
}

static u8 return_echo_phase(void) {
    if (run_state.dungeon_puzzles & RUN_DEEP_GATE_BIT) return 0x40;
    if (run_state.dungeon_phase & RUN_DEEP_PHASE_OPEN_BIT) return 0x20;
    if (run_state.dungeon_phase & RUN_DEEP_WARDEN_BIT) return 0x10;
    if (run_state.dungeon_puzzles & RUN_WAYSTONE_BIT) return 0x08;
    if (run_state.dungeon_puzzles & RUN_WARDEN_BOON_BIT) return 0x04;
    if (run_state.rift_sigils
        & RUN_STAGE_SIGIL_BIT(run_state.bosses_beaten)) return 0x02;
    if (run_state.dungeon_puzzles & RUN_TRIAL_BIT) return 0x01;
    return 0;
}

static void choose_reaper_hunt(void) {
    run_state.return_echo_flags |= RUN_REAPER_HUNT_BIT;
    room_return_echo_kind = 5;
    room_encounter_kind = ENCOUNTER_HUNT;
    room_roster_kind = ROOM_ROSTER_MIXED;
}

static void apply_return_echo(u8 variant);

void dungeon_director_choose_return(u8 eligible, u8 was_seen) BANKED {
    u8 phase;
    u8 variant;
    if (!eligible || (run_state.dungeon_puzzles & RUN_REAPER_CLEARED_BIT))
        return;
    if (RUN_VISIT_RESUMING()) {
        // CONTINUE: what this visit's build chose, nothing new (#1819).
        phase = run_state.chart_flags;
        if (phase & RUN_VISIT_CLEARED_BIT) return;
        phase = (u8)((phase & RUN_VISIT_ECHO_MASK) >> RUN_VISIT_ECHO_SHIFT);
        if (phase == 5) choose_reaper_hunt();
        else if (phase && phase < 5) apply_return_echo((u8)(phase - 1));
        return;
    }
    phase = return_echo_phase();
    // Once begun, the hunt waits in every visited room. Before that, the
    // first eligible progressed return leg springs it; reaching
    // the deep court remains a guarantee for a route that never doubled back.
    // A named signature encounter should not be hidden behind a 25% miss that
    // can make an entire playthrough appear not to contain it.
    if (run_state.return_echo_flags & RUN_REAPER_HUNT_BIT) {
        if (was_seen) choose_reaper_hunt();
        return;
    }
    if ((was_seen && phase >= 0x02)
        || run_state_dungeon_local() == 15) {
        choose_reaper_hunt();
        return;
    }
    if (!was_seen) return;
    if (!phase || (run_state.return_echo_flags & phase)) return;
    run_state.return_echo_flags |= phase;
    variant = (u8)(((u8)(run_state.run_seed >> 8)
        + run_state.room_counter + run_state.bosses_beaten + phase) & 3);
    apply_return_echo(variant);
}

static void apply_return_echo(u8 variant) {
    room_return_echo_kind = (u8)(variant + 1);
    if (variant == 0) {
        if (room_roster_kind == ROOM_ROSTER_BROOD)
            room_roster_kind = ROOM_ROSTER_MIXED;
        else if (room_roster_kind == ROOM_ROSTER_MIXED)
            room_roster_kind = ROOM_ROSTER_PAIR;
        else {
            room_roster_kind = ROOM_ROSTER_BROOD;
            if (room_roster_secondary != 0xFF)
                room_roster_primary = room_roster_secondary;
        }
    } else if (variant == 1) {
        room_encounter_kind = ENCOUNTER_WAVE;
    } else if (variant == 2) {
        room_encounter_kind = ENCOUNTER_TRAP;
        room_encounter_timer = 50;
    } else {
        static const u8 echo_leader[3] = {
            ENEMY_ORC, ENEMY_BOMBER, ENEMY_WARLOCK
        };
        // A return miniboss must be physically larger than its escort. Cycle
        // the three champion-scale bruiser bodies rather than promoting an
        // arbitrary 8x8 roster creature and hoping a cyan tint sells it.
        room_encounter_kind = ENCOUNTER_ELITE;
        room_roster_kind = ROOM_ROSTER_COMMAND;
        room_roster_secondary = echo_leader[run_state.bosses_beaten % 3];
    }
}

u8 dungeon_director_adjust_initial_count(u8 proposed) BANKED {
    // Riftwild fields are a journey, not a dungeon arena: a seeded 3..6
    // band with about one quiet field in four (audit L5). The rolled count
    // has already consumed its RNG draws, so dungeon procgen is untouched.
    // Only the ordinary-encounter branch calls this; Wardens are mini-bosses.
    if (run_state.world_mode) return riftwild_field_enemy_count(proposed);
    if (room_encounter_kind == ENCOUNTER_HUNT) return 0;
    // A first-visit trap starts with visible sentries; the later pack changes
    // pressure instead of presenting an apparently empty field. A warned
    // return ambush may retain its hush because it is explicitly a revisit.
    if (room_encounter_kind == ENCOUNTER_TRAP) {
        u8 cap;
        if (room_return_echo_kind == 3) return 0;
        cap = RUN_IS_EASY() ? 2 : 3;
        return proposed > cap ? cap : proposed;
    }
    // A changed roster was formerly only a seed-level distinction. Add a
    // compact reinforcement so this return variant is visible in play.
    if (room_return_echo_kind == 1)
        return (u8)(proposed + (RUN_IS_EASY() ? 1 : 2));
    if (room_return_echo_kind == 2) return proposed;
    if (room_encounter_kind == ENCOUNTER_WAVE)
        return (u8)((proposed + 1) >> 1);
    if (room_encounter_kind == ENCOUNTER_HOLD) {
        u8 cap = RUN_IS_EASY() ? 3 : 4;
        return proposed > cap ? cap : proposed;
    }
    return proposed;
}

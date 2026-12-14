#pragma bank 7

#include <gb/gb.h>
#include "game/procgen_spawn.h"

#include "audio/sfx.h"
#include "audio/music_director.h"
#include "core/rng.h"
#include "core/types.h"
#include "game/dungeon_director.h"
#include "game/law_lock.h"
#include "game/enemy_ai.h"
#include "game/entity.h"
#include "game/pickup.h"
#include "game/player.h"
#include "game/procgen.h"
#include "game/room.h"
#include "game/run_state.h"
#include "game/stage_event.h"
#include "render/tiles.h"
#include "content.h"

u8 room_encounter_kind;
u8 room_encounter_phase;
u16 room_encounter_timer;
u8 room_encounter_complete;
u8 room_encounter_reward_pending;
u8 room_objective_dir;
u8 room_encounter_target;
u8 room_roster_kind;
u8 room_roster_primary;
u8 room_roster_secondary;
u8 room_return_echo_kind;

static u8 encounter_spawn_clock;
static u8 room_roster_ordinal;
static u8 return_echo_alert_pending;
static u8 nook_pending;
u8 dungeon_return_spawn_swarm(void) BANKED;

static u8 weighted_stage_enemy(u8 stage, u8 roll) {
    u8 i, sum = 0;
    for (i = 0; i < stage_pool_n[stage]; ++i) {
        sum = (u8)(sum + stage_pool_w[stage][i]);
        if (roll < sum) return stage_pool_ids[stage][i];
    }
    return stage_pool_ids[stage][0];
}

// A whole brood of heavy ring casters would erase the readable gaps that
// make those specialists interesting. Bramble Sprites are lane-shaping orbit
// fighters that can shelter one another behind generated cover, while the
// Shard Crab's bait-and-counter contract becomes a tedious melee wall when
// every minion owns it. They may still lead one Command pack or appear at
// their authored weight in Mixed rooms; only the repeated primary/paired
// species slots exclude them.
static u8 enemy_can_fill_room(u8 id) {
    return id != ENEMY_BRAMBLE_SPRITE
        && id != ENEMY_SHARD_CRAB
        && id != ENEMY_FACET_RAM
        && id != ENEMY_RUNE_LANTERN
        && id != ENEMY_DREAD_BELL
        && id != ENEMY_RIFT_WARDEN
        && id != ENEMY_RIFT_CANTOR
        && id != ENEMY_VEIL_MAGUS
        && id != ENEMY_HEX_WALKER   /* capped at 3 (#641) */
        && id != ENEMY_ZAG_DART     /* capped at 2 (#641) */
        && id != ENEMY_VAULT_HAND
        && id != ENEMY_BANE_BRUTE
        /* 40..44 (Leybeam, Fuse Hurler, Sun/Nox Basilisk, Bubble) and
           every lane-13 odd body after them. */
        && id < ENEMY_LEYBEAM;
}

static u8 themed_stage_enemy(u8 stage, u8 start, u8 avoid) {
    u8 i;
    for (i = 0; i < stage_pool_n[stage]; ++i) {
        u8 slot = (u8)(start + i);
        while (slot >= stage_pool_n[stage])
            slot = (u8)(slot - stage_pool_n[stage]);
        {
            u8 id = stage_pool_ids[stage][slot];
            if (id != avoid && enemy_can_fill_room(id)) return id;
        }
    }
    return stage_pool_ids[stage][0];
}

u8 dungeon_director_pick_stage_enemy(u8 stage_raw) BANKED {
    u8 stage = (u8)(stage_raw % N_STAGES);
    u8 roll = rng_range(stage_pool_total[stage]);
    u8 id;
    if (room_roster_kind == ROOM_ROSTER_BROOD) {
        id = room_roster_primary;
    } else if (room_roster_kind == ROOM_ROSTER_PAIR) {
        id = (room_roster_ordinal & 1)
            ? room_roster_secondary : room_roster_primary;
    } else if (room_roster_kind == ROOM_ROSTER_COMMAND) {
        // The first body is the visible captain/support; every later body is
        // the same minion species. Spawn placement may reject a hazard site,
        // but the room still never dissolves into unrelated weighted rolls.
        id = room_roster_ordinal ? room_roster_primary
            : room_roster_secondary;
    } else {
        id = weighted_stage_enemy(stage, roll);
    }
    room_roster_ordinal++;
    return id;
}

// The same nine aprons used by initial wide-court placement. Procgen carves
// each one before population, but the Dungeon Law is laid after it and its
// wall moves with the law state: site 1 (26,25) is law wall in state 1.
// procgen_settle_spawn moves a closed site's body to the nearest clear cell
// (#1098).
static const u8 wave_x[9] = { 15, 26, 23, 9, 4, 27, 15, 23, 9 };
static const u8 wave_y[9] = {  8, 25,  6,23, 8,  6, 19, 19,27 };

static u8 spawn_wave(u8 count, u8 make_target) {
    u8 made = 0;
    u8 attempt = 0;
    u8 offset = (u8)((run_state.room_counter + room_encounter_phase * 3) % 9);
    while (made < count && attempt < 18) {
        u8 site = (u8)(offset + attempt);
        u8 tx, ty, idx;
        i16 dx, dy;
        while (site >= 9) site = (u8)(site - 9);
        tx = wave_x[site];
        ty = wave_y[site];
        attempt++;
        dx = (i16)tx * 8 - (i16)player.x;
        dy = (i16)ty * 8 - (i16)player.y;
        if (dx < 0) dx = -dx;
        if (dy < 0) dy = -dy;
        if (dx < 40 && dy < 40) continue;
        idx = enemy_spawn(dungeon_director_pick_stage_enemy(
            run_state.bosses_beaten), tx, ty);
        if (idx == 0xFF) break;
        // #1098: the law wall can close a site (site 1 in law state 1).
        procgen_settle_spawn(idx);
        {
            u8 stage = run_state.bosses_beaten;
            u8 bonus;
            if (stage > 24) stage = 24;
            // Same bonus as before; one expression is 4 bytes smaller and
            // bank 7 has none to spare.
            bonus = (u8)((stage >> 1) + (RUN_IS_EASY() ? 1 : 2));
            entities[idx].hp = (u8)(entities[idx].hp + bonus);
            // A dynamic target is always visually and mechanically legible.
            if (make_target && made == 0) {
                entities[idx].flags |= EF_ELITE;
                entities[idx].palette = 0x06;
                room_encounter_target = idx;
                if (RUN_IS_EASY())
                    entities[idx].hp = (u8)(entities[idx].hp
                        + ((entities[idx].hp + 1) >> 1));
                else
                    entities[idx].hp = (u8)(entities[idx].hp << 1);
                entities[idx].damage++;
            }
        }
        fx_spawn(SPR_FX_IMPACT, 0x06,
            (i16)tx * 8, (i16)ty * 8, 18);
        made++;
    }
    if (made) {
        sfx_play(SFX_ROAR);
        room_shake(1, 10);
    }
    return made;
}

static u8 target_alive(void) {
    return room_encounter_target < MAX_ENTITIES
        && (entities[room_encounter_target].flags & EF_ACTIVE)
        && entities[room_encounter_target].type == ENT_ENEMY;
}

static void finish_directive(u8 reward) {
    room_encounter_phase = 2;
    room_encounter_complete = 1;
    room_encounter_reward_pending = reward;
}

void dungeon_director_reset(void) BANKED {
    room_encounter_kind = ENCOUNTER_SKIRMISH;
    room_encounter_phase = 0;
    room_encounter_timer = 0;
    room_encounter_complete = 0;
    room_encounter_reward_pending = 0;
    room_objective_dir = DIR_NONE;
    room_encounter_target = 0xFF;
    encounter_spawn_clock = 0;
    room_roster_kind = ROOM_ROSTER_MIXED;
    room_roster_primary = 0xFF;
    room_roster_secondary = 0xFF;
    room_roster_ordinal = 0;
    room_return_echo_kind = 0;
    room_return_guard_ticks = 0;
    return_echo_alert_pending = 0;
    nook_pending = 0;
}

void dungeon_director_prepare_roster(u8 eligible) BANKED {
    u8 stage;
    u8 mix;
    u8 first;
    u8 second;
    if (!eligible) return;
    stage = (u8)(run_state.bosses_beaten % N_STAGES);
    mix = (u8)run_state.run_seed;
    mix ^= (u8)(run_state.run_seed >> 8);
    mix ^= (u8)(run_state.run_seed >> 16);
    mix ^= (u8)(run_state.run_seed >> 24);
    mix = (u8)(mix + run_state.room_counter * 13
        + run_state.bosses_beaten * 29);
    room_roster_kind = (u8)(mix & 3);
    first = (u8)((mix >> 2) % stage_pool_n[stage]);
    room_roster_primary = themed_stage_enemy(stage, first, 0xFF);
    second = (u8)(first + 1 + ((mix >> 5) & 3));
    if (room_roster_kind == ROOM_ROSTER_COMMAND) {
        // Command rooms deliberately admit one specialist leader, including
        // a Bell, Warden, Lantern, or Cantor, but never duplicate it.
        u8 i;
        for (i = 0; i < stage_pool_n[stage]; ++i) {
            u8 slot = (u8)(second + i);
            while (slot >= stage_pool_n[stage])
                slot = (u8)(slot - stage_pool_n[stage]);
            room_roster_secondary = stage_pool_ids[stage][slot];
            if (room_roster_secondary != room_roster_primary) break;
        }
    } else {
        room_roster_secondary = themed_stage_enemy(
            stage, second, room_roster_primary);
    }
}

void dungeon_director_choose(u8 eligible, u8 was_seen) BANKED {
    u8 signature;
    if (!eligible || was_seen) return;
    signature = (u8)((u8)run_state.run_seed
        + run_state.room_counter
        + (u8)(run_state.bosses_beaten * 3));
    signature &= 7;
    if (signature == 7 && run_state.bosses_beaten == 0)
        nook_pending = 1;
    // Canonical Stage 1 needs one more room whose pressure changes over time,
    // not merely another static pile of HP. This raises its large-court
    // directive cadence from four to five eighths; Tester Easy and every
    // Colossus room retain their existing curve.
    if (signature == 1 && run_state.bosses_beaten == 0 && !RUN_IS_EASY())
        room_encounter_kind = ENCOUNTER_WAVE;
    else if (signature == 2) room_encounter_kind = ENCOUNTER_TRAP;
    else if (signature == 3) room_encounter_kind = ENCOUNTER_WAVE;
    else if (signature == 5) room_encounter_kind = ENCOUNTER_ELITE;
    else if (signature == 6) room_encounter_kind = ENCOUNTER_HOLD;
    if (room_encounter_kind == ENCOUNTER_TRAP) room_encounter_timer = 50;
    else if (room_encounter_kind == ENCOUNTER_HOLD) {
        room_encounter_timer = RUN_IS_EASY() ? 360 : 480;
        encounter_spawn_clock = 120;
    }
}

void dungeon_director_configure_initial(u8 idx, u8 ordinal) BANKED {
    u8 stage;
    if (idx >= MAX_ENTITIES) return;
    stage = run_state.bosses_beaten;
    if (stage > 24) stage = 24;
    // This is the ordinary room depth curve, moved cold-side so procgen's
    // already-dense bank does not duplicate director-specific branches.
    entities[idx].hp = (u8)(entities[idx].hp + 1 + (stage >> 1));
    // Normal Stage 1 enemies need one additional clean hit so its increased
    // population does not remain a crowd of paper targets. Boss setup never
    // passes through this ordinary-encounter hook.
    if (stage == 0 && !RUN_IS_EASY()) entities[idx].hp++;
    if (room_encounter_kind != ENCOUNTER_SKIRMISH && !RUN_IS_EASY())
        entities[idx].hp++;
    if (room_encounter_kind == ENCOUNTER_ELITE && ordinal == 0) {
        entities[idx].flags |= EF_ELITE;
        entities[idx].palette = 0x06;
        room_encounter_target = idx;
        if (RUN_IS_EASY())
            entities[idx].hp = (u8)(entities[idx].hp
                + ((entities[idx].hp + 1) >> 1));
        else
            entities[idx].hp = (u8)(entities[idx].hp << 1);
        entities[idx].damage++;
        if (room_return_echo_kind == 4) {
            dungeon_return_configure_target(idx, stage);
            entities[idx].damage++;
        }
    }
}

u8 dungeon_director_goal_cell(void) BANKED {
    u8 size = run_state_dungeon_size();
    if (run_state.world_mode || RUN_ROOM_IS_TOWN(run_state.room_counter))
        return 0xFF;
    if (!(run_state.dungeon_puzzles & RUN_TRIAL_BIT))
        return run_state.mission_trial_cell;
    if (run_state.mission_order & 1) {
        if (!(run_state.dungeon_puzzles & RUN_WARDEN_BOON_BIT))
            return run_state.mission_warden_cell;
        if (!(run_state.rift_sigils
                & RUN_STAGE_SIGIL_BIT(run_state.bosses_beaten)))
            return run_state.mission_sigil_cell;
    } else {
        if (!(run_state.rift_sigils
                & RUN_STAGE_SIGIL_BIT(run_state.bosses_beaten)))
            return run_state.mission_sigil_cell;
        if (!(run_state.dungeon_puzzles & RUN_WARDEN_BOON_BIT))
            return run_state.mission_warden_cell;
    }
    if (!(run_state.dungeon_puzzles & RUN_WAYSTONE_BIT))
        return run_state.mission_waystone_cell;
    if (!(run_state.dungeon_phase & RUN_DEEP_WARDEN_BIT))
        return run_state.mission_deep_warden_cell;
    if (!(run_state.dungeon_phase & RUN_DEEP_PHASE_OPEN_BIT))
        return run_state.mission_deep_switch_cell;
    if (!(run_state.dungeon_puzzles & RUN_DEEP_GATE_BIT))
        return run_state.mission_deep_gate_cell;
    return (u8)(size - 1);
}

u8 dungeon_director_direction_from(u8 start) BANKED {
    u8 target = dungeon_director_goal_cell();
    u8 parent[MAX_DUNGEON_CELLS];
    u8 queue[MAX_DUNGEON_CELLS];
    u8 head = 0, tail = 0, i;
    law_lock_waypoint = target;
    if (target == 0xFF || target == start) return DIR_NONE;
    // A Law Lock routes over (cell x Law state): never into a closed gate,
    // and via the altar the route must flip at (law_lock_waypoint).
    if (law_lock_active()) return law_lock_route(start, target);
    for (i = 0; i < MAX_DUNGEON_CELLS; ++i) parent[i] = 0xFF;
    parent[start] = start;
    queue[tail++] = start;
    while (head < tail) {
        u8 cell = queue[head++];
        u8 dir;
        for (dir = DIR_N; dir <= DIR_W; ++dir) {
            u8 next = run_state_dungeon_cell_neighbor(cell, dir);
            if (next == 0xFF || parent[next] != 0xFF) continue;
            parent[next] = cell;
            if (next == target) {
                u8 step = target;
                while (parent[step] != start) step = parent[step];
                for (dir = DIR_N; dir <= DIR_W; ++dir)
                    if (run_state_dungeon_cell_neighbor(start, dir) == step)
                        return dir;
                return DIR_NONE;
            }
            queue[tail++] = next;
        }
    }
    return DIR_NONE;
}

void dungeon_director_refresh_route(void) BANKED {
    room_objective_dir = dungeon_director_direction_from(
        run_state_dungeon_cell());
}

void dungeon_director_activate(void) BANKED {
    dungeon_director_refresh_route();
    music_director_refresh();
    if (room_encounter_kind != ENCOUNTER_SKIRMISH
        && room_encounter_kind != ENCOUNTER_STAGE_EVENT)
        room_combat_sealed = 1;
    if (room_return_echo_kind) return_echo_alert_pending = 1;
}

u8 dungeon_director_update(u8 alive) BANKED {
    room_encounter_complete = 0;
    if (room_return_guard_ticks) room_return_guard_ticks--;
    // Procgen and tile upload run under a blanked display. Defer the sensory
    // beat until the first live combat frame so it cannot disappear inside a
    // doorway transaction.
    if (return_echo_alert_pending) {
        return_echo_alert_pending = 0;
        sfx_play(SFX_ROAR);
        room_shake(2, 18);
    }
    if (nook_pending && !alive && room_encounter_kind == ENCOUNTER_SKIRMISH) {
        i16 dx = player.x < room_world_width / 2
            ? player.x : room_world_width - 16 - player.x;
        i16 dy = player.y < room_world_height / 2
            ? player.y : room_world_height - 16 - player.y;
        if (dx < 64 && dy < 64) {
            if ((entity_anim_counter & 31) == 0)
                fx_spawn(SPR_FX_MUZZLE, 6, player.x, player.y - 8, 24);
            if (dx < 32 && dy < 32) {
                pickup_spawn(PICKUP_COIN_5, FIX8(player.x), FIX8(player.y));
                pickup_spawn_mp(FIX8(player.x + 8), FIX8(player.y));
                sfx_play(SFX_CLEAR);
                nook_pending = 0;
            }
        }
    }
    if (room_encounter_kind == ENCOUNTER_SKIRMISH
        || room_encounter_phase == 2) return alive;

    // Animated biome hazards are their own room verb. Reuse the director call
    // the combat loop already pays for, keeping ordinary rooms at video rate.
    if (room_encounter_kind == ENCOUNTER_STAGE_EVENT) {
        stage_event_tick();
    } else if (room_encounter_kind == ENCOUNTER_TRAP) {
        if (room_encounter_timer) {
            room_encounter_timer--;
            if (room_encounter_timer == 24) sfx_play(SFX_TICK);
            if (room_encounter_timer == 0) {
                alive = (u8)(alive + spawn_wave((u8)(RUN_IS_EASY() ? 3
                    : 4 + (run_state.bosses_beaten >= 3)), 0));
                room_encounter_phase = 1;
            }
        } else if (room_encounter_phase == 1 && alive == 0) {
            finish_directive(0);
        }
    } else if (room_encounter_kind == ENCOUNTER_WAVE) {
        if (room_encounter_phase == 0 && alive <= 2
            && run_state.bosses_beaten == 0 && !RUN_IS_EASY()) {
            if (!room_encounter_timer) {
                room_encounter_timer = 36;
                sfx_play(SFX_ROAR);
                room_shake(1, 12);
            } else if (--room_encounter_timer == 0) {
                room_encounter_phase = 1;
                alive = (u8)(alive + spawn_wave(3, 0));
            }
        } else if (alive == 0 && room_encounter_phase == 0) {
            room_encounter_phase = 1;
            alive = spawn_wave((u8)(RUN_IS_EASY() ? 2
                : 3 + (run_state.bosses_beaten >= 4)), 0);
        } else if (alive == 0 && room_encounter_phase == 1) {
            finish_directive(0);
        }
    } else if (room_encounter_kind == ENCOUNTER_ELITE
        || room_encounter_kind == ENCOUNTER_HUNT) {
        if (!target_alive()) finish_directive(1);
        else if (room_return_echo_kind >= 4 && room_encounter_phase == 0) {
            if (room_encounter_timer) {
                room_encounter_timer--;
                if (room_encounter_timer == 30) {
                    sfx_play(SFX_ROAR);
                    room_shake(1, 12);
                }
            } else if (alive < 5) {
                alive = (u8)(alive + dungeon_return_spawn_swarm());
                room_encounter_phase = 1;
            }
        }
    } else if (room_encounter_kind == ENCOUNTER_HOLD) {
        if (room_encounter_timer) room_encounter_timer--;
        if (encounter_spawn_clock) encounter_spawn_clock--;
        if (room_encounter_timer && encounter_spawn_clock == 0 && alive < 7) {
            alive = (u8)(alive + spawn_wave(1, 0));
            encounter_spawn_clock = 120;
        }
        if (room_encounter_timer == 0) {
            sfx_play(SFX_CLEAR);
            finish_directive(1);
        }
    }
    return alive;
}

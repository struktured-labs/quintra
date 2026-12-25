#pragma bank 40
// Ordinary-room respawn cooldown. Lives with other run_state helpers
// outside bank 0 so _HOME stays inside 0x4000 after the #181 merge. Bank 40
// since #1087: bank 24 had no room left for the uncleared-room memory.

#include "core/types.h"
#include "game/run_state.h"
#include "game/dungeon_director.h"
#include "game/entity.h"
#include "game/puzzle.h"
#include "generated/enemies.h"

u8 room_respawn_bypass;

static u8 room_respawn_tag(void) {
    return run_state.world_mode ? 2 : 1;
}

static u8 room_respawn_excluded(void) {
    u8 local;
    if (room_respawn_bypass) return 1;
    if (run_state_is_boss_room() || run_state_was_cleared_boss()
        || run_state_is_miniboss() || run_state_is_shop()
        || run_state_is_sanctuary()
        || run_state_room_is_town(run_state.room_counter)
        || room_encounter_kind == ENCOUNTER_HUNT
        || room_return_echo_kind)
        return 1;
    if (run_state.world_mode) return 0;
    local = run_state_dungeon_local();
    if (local == run_state.mission_trial_cell
        || local == run_state.mission_waystone_cell
        || local == run_state.mission_deep_switch_cell
        || local == run_state.mission_deep_gate_cell
        || local == run_state.mission_warden_cell
        || local == run_state.mission_sigil_cell
        || local == run_state.mission_deep_warden_cell)
        return 1;
    return 0;
}

// #1087: a slot's tag is the area tag (1 dungeon, 2 Riftwild) in bits 0..1
// and, for a room left uncleared, the bodies already felled in bits 2..7. A
// tag with no kill bits is a full clear (#162), so older suspends, whose
// tags are 1 or 2, read exactly as before and the run_state size is unchanged.
#define ROOM_TAG_AREA_MASK 0x03u
#define ROOM_TAG_KILL_SHIFT 2
#define ROOM_TAG_KILL_MAX 63u

u8 room_respawn_kills;

static u8 room_respawn_find(u8 area, u8 id) {
    u8 i;
    for (i = 0; i < ROOM_RESPAWN_SLOTS; ++i) {
        if (run_state.room_clear_tag[i]
            && (run_state.room_clear_tag[i] & ROOM_TAG_AREA_MASK) == area
            && run_state.room_clear_id[i] == id) return i;
    }
    return 0xFF;
}

// The matching slot, else an empty one, else the oldest.
static u8 room_respawn_slot(u8 area, u8 id) {
    u8 i, empty, oldest, age, oldest_age;
    i = room_respawn_find(area, id);
    if (i != 0xFF) return i;
    empty = 0xFF;
    oldest = 0;
    oldest_age = 0;
    for (i = 0; i < ROOM_RESPAWN_SLOTS; ++i) {
        if (empty == 0xFF && run_state.room_clear_tag[i] == 0)
            empty = i;
        age = (u8)(run_state.room_visit_seq - run_state.room_clear_seq[i]);
        if (age >= oldest_age) {
            oldest_age = age;
            oldest = i;
        }
    }
    return (empty != 0xFF) ? empty : oldest;
}

// 0: populate as usual. ROOM_RESPAWN_FULL: cleared, stay empty. Otherwise
// the number of bodies felled on a recent visit that left it uncleared.
u8 run_state_room_on_cooldown(void) BANKED {
    u8 i, tag, delta;
    if (room_respawn_excluded()) return 0;
    i = room_respawn_find(room_respawn_tag(), run_state.room_counter);
    if (i == 0xFF) return 0;
    delta = (u8)(run_state.room_visit_seq - run_state.room_clear_seq[i]);
    // #1819: this visit was already counted when the hero walked in.
    if (RUN_VISIT_RESUMING() && delta) delta--;
    if (delta >= ROOM_RESPAWN_COOLDOWN) {
        run_state.room_clear_tag[i] = 0;
        return 0;
    }
    tag = run_state.room_clear_tag[i] >> ROOM_TAG_KILL_SHIFT;
    return tag ? tag : ROOM_RESPAWN_FULL;
}

void run_state_note_room_visit(void) BANKED {
    run_state.room_visit_seq++;
}

void run_state_record_room_clear(void) BANKED {
    u8 i, tag;
    run_state.chart_flags |= RUN_VISIT_CLEARED_BIT;   // #1819
    if (room_respawn_excluded()) return;
    tag = room_respawn_tag();
    i = room_respawn_slot(tag, run_state.room_counter);
    run_state.room_clear_tag[i] = tag;
    run_state.room_clear_id[i] = run_state.room_counter;
    run_state.room_clear_seq[i] = run_state.room_visit_seq;
}

// #1087: n more of this room's bodies fell while some still stand. Stamp the
// running total so a quick leave and re-entry does not restore them.
// Puzzle rooms keep their full cast: a penned inmate is part of the puzzle.
void run_state_record_room_kills(u8 n) BANKED {
    u8 i, area, total;
    if (room_respawn_excluded() || room_puzzle_kind) return;
    total = (u8)(room_respawn_kills + n);
    if (total < room_respawn_kills || total > ROOM_TAG_KILL_MAX)
        total = ROOM_TAG_KILL_MAX;
    room_respawn_kills = total;
    area = room_respawn_tag();
    i = room_respawn_slot(area, run_state.room_counter);
    // A full-clear stamp from this visit is never downgraded.
    if (run_state.room_clear_tag[i] == area
        && run_state.room_clear_id[i] == run_state.room_counter) return;
    run_state.room_clear_tag[i] = (u8)(area | (total << ROOM_TAG_KILL_SHIFT));
    run_state.room_clear_id[i] = run_state.room_counter;
    run_state.room_clear_seq[i] = run_state.room_visit_seq;
}

// #1087: the room's own bodies, tagged once generation (and any cooled
// despawn) is done. A wave, swarm or split spawned later starts untagged,
// and entity_spawn clears the tag when a slot is reused.
void run_state_mark_room_bodies(void) BANKED {
    u8 i;
    for (i = 0; i < MAX_ENTITIES; ++i) {
        if (entities[i].type != ENT_ENEMY || !(entities[i].flags & EF_ACTIVE))
            continue;
        if (ENEMY_IS_IMMORTAL_BUBBLE(&entities[i])) continue;
        entities[i].flags |= EF_ROOM_BODY;
    }
}

// ROOM_RESPAWN_FULL despawns the pack; a kill count removes that many bodies
// (from the top of the table) and carries the count into this visit. An
// immortal Bubble is a room hazard, not a body, and is never counted.
void run_state_despawn_cooled_enemies(u8 n) BANKED {
    u8 i, left;
    if (n != ROOM_RESPAWN_FULL) room_respawn_kills = n;
    left = n;
    for (i = MAX_ENTITIES; i-- > 0 && left;) {
        if (entities[i].type != ENT_ENEMY || !(entities[i].flags & EF_ACTIVE))
            continue;
        if (n != ROOM_RESPAWN_FULL && ENEMY_IS_IMMORTAL_BUBBLE(&entities[i]))
            continue;
        entity_kill(i);
        if (n != ROOM_RESPAWN_FULL) left--;
    }
}

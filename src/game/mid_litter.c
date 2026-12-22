#pragma bank 50

// Mid-sized litter (docs/superpowers/specs/2026-12-14-mid-sized-litter.md).
//
// The Riftwild rolls its field bodies one at a time, so its 16x16 Orcs and
// Hex Walkers turn up mixed in with the small monsters. Dungeon rooms use
// roster grammar instead (brood/pair/command), so their 16x16 bodies arrive
// as whole broods in Verdant/Ember/Golden and almost never in Shadow Keep,
// Bloodmoon or Void Sanctum (3..6% of bodies on main a6f5669).
//
// This pass runs once after population. In stages 4..9 an ordinary combat
// room that holds fewer than mid_litter_quota[stage] 16x16 bodies has small
// plain bodies turned into the stage's bruisers until it holds the quota.
// A mixed room takes up to the quota; a command pack's captain or a pair's
// small half (three bodies at most) becomes the bruiser; a brood, or a
// pair or pack that cannot promote, takes up to the quota as extra bodies
// and keeps at least two of its own species.
// Orc, Bomber and Warlock art is resident in every dungeon (tiles.c), so the
// pass costs no VRAM. It draws no RNG, keeps the head count, and carries each
// body's stage HP/damage bonus over (as enemy_odd.c's become_themed does).

#include <gb/gb.h>
#include <string.h>
#include "core/types.h"
#include "game/dungeon_director.h"
#include "game/enemy_curve.h"
#include "game/enemy_def.h"
#include "game/entity.h"
#include "game/mid_litter.h"
#include "game/player.h"
#include "game/room.h"
#include "game/run_state.h"
#include "content.h"

// Crystal, Verdant and Ember keep main's rooms: Crystal is the first
// dungeon (attract demos, perf fixture) and the other two are already the
// most 16x16-heavy stages.
const u8 mid_litter_quota[N_STAGES] = { 0, 0, 0, 1, 1, 2, 1, 2, 2 };

// The bruisers each stage mixes in, in order. Warlock shares OBJ slot 64
// with Cinder Maw, which only Ember rolls, so it never appears there.
static const u8 litter_species[N_STAGES][2] = {
    { ENEMY_ORC,     ENEMY_ORC     },
    { ENEMY_ORC,     ENEMY_ORC     },
    { ENEMY_ORC,     ENEMY_ORC     },
    { ENEMY_WARLOCK, ENEMY_ORC     },   // Frost Vault
    { ENEMY_ORC,     ENEMY_WARLOCK },   // Toxic Mire (Bomber broods already)
    { ENEMY_WARLOCK, ENEMY_ORC     },   // Shadow Keep
    { ENEMY_WARLOCK, ENEMY_BOMBER  },   // Golden Temple (Orc broods already)
    { ENEMY_ORC,     ENEMY_BOMBER  },   // Bloodmoon (Warlock in its pool)
    { ENEMY_WARLOCK, ENEMY_BOMBER  },   // Void Sanctum
};

// The same set entity.c's enemy_is_big16 draws as 2x2.
static u8 is_mid(u8 id) {
    return id == ENEMY_STONE_SENTINEL || id == ENEMY_ORC
        || id == ENEMY_BOMBER || id == ENEMY_WARLOCK
        || id == ENEMY_CINDER_MAW
        || (id >= ENEMY_FACET_RAM && id <= ENEMY_ZAG_DART)
        || id == ENEMY_FUSE_HURLER
        || id >= ENEMY_CINDER_HOPPER;
}

// Small plain bodies only: no specialists, casters that set a room's pace,
// stationary mines, or species whose identity is the room's (#641 caps).
static u8 may_convert(u8 slot) {
    entity_t *e = &entities[slot];
    u8 id;
    if (!(e->flags & EF_ACTIVE) || e->type != ENT_ENEMY) return 0;
    if (e->flags & (EF_ELITE | EF_ALPHA)) return 0;
    if (slot == room_encounter_target) return 0;
    id = e->ai_data[0];
    if (id >= ENEMY_FACET_RAM || is_mid(id)) return 0;
    if (id == ENEMY_MIRE_SPORE || id == ENEMY_RIFT_CANTOR
        || id == ENEMY_DREAD_BELL || id == ENEMY_RIFT_WARDEN
        || id == ENEMY_RUNE_LANTERN || id == ENEMY_ECHO_GUARD
        || id == ENEMY_GLOAM_LEECH)
        return 0;
    return 1;
}

static u8 ordinary_room(void) {
    u8 local;
    if (run_state.world_mode) return 0;
    if (RUN_ROOM_IS_TOWN(run_state.room_counter)) return 0;
    if (run_state_is_boss_room() || run_state_is_miniboss()
        || run_state_is_shop() || run_state_was_cleared_boss())
        return 0;
    if (room_encounter_kind != ENCOUNTER_SKIRMISH
        && room_encounter_kind != ENCOUNTER_WAVE)
        return 0;
    if (run_state_dungeon_cell() == run_state_dungeon_entry_cell()) return 0;
    // Mission cells host puzzles, Wardens and the Sigil: leave them be.
    local = run_state_dungeon_local();
    if (local == run_state.mission_trial_cell
        || local == run_state.mission_sigil_cell
        || local == run_state.mission_warden_cell
        || local == run_state.mission_waystone_cell
        || local == run_state.mission_deep_warden_cell
        || local == run_state.mission_deep_switch_cell
        || local == run_state.mission_deep_gate_cell)
        return 0;
    return 1;
}

static void convert(u8 slot, u8 to) {
    entity_t *e = &entities[slot];
    enemy_def_t was, def;
    u8 dmg_bonus;
    enemy_load_def(e->ai_data[0], &was);
    enemy_load_def(to, &def);
    dmg_bonus = (e->damage > was.stats.damage)
        ? (u8)(e->damage - was.stats.damage) : 0;
    memset(&e->ai_data[1], 0, 6);
    e->ai_data[0] = to;
    e->sprite_tile = def.sprite_set;
    e->palette = def.palette;
    // Same rule as become_themed: the body keeps what it had over its own
    // curved base (#1268 stage curve), on the new species' curved base.
    e->hp = enemy_curve_retheme_hp(e->hp, was.stats.hp, def.stats.hp);
    e->damage = (u8)(def.stats.damage + dmg_bonus);
    e->hitbox = (u8)0xDD;
    e->vx = e->vy = 0;
    e->state = (u8)(slot & 7);
    e->state_timer = 30;
}

static u8 dist8(i16 a, i16 b) {
    i16 d = a - b;
    if (d < 0) d = -d;
    return d > 255 ? 255 : (u8)d;
}

// A command pack's captain is its one room_roster_secondary body. A small
// plain captain becomes the stage's first litter species and the roster's
// secondary follows it, so the pack is still one leader plus one minion
// species. Specialist leaders (Bell, Warden, Lantern, Cantor and the
// lane-12/13 bodies) and captains that are already 16x16 stay.
static u8 promote_captain(u8 to) {
    u8 i, cap = 0xFF, ok;
    u8 id = room_roster_secondary;
    if (id == to || id >= ENEMY_FACET_RAM || is_mid(id)) return 0;
    for (i = 0; i < MAX_ENTITIES; ++i) {
        entity_t *e = &entities[i];
        if (!(e->flags & EF_ACTIVE) || e->type != ENT_ENEMY) continue;
        if (e->ai_data[0] == to) return 0; // its minions already wear it
        if (e->ai_data[0] != id) continue;
        if (cap != 0xFF) return 0;         // not a single captain
        cap = i;
    }
    if (cap == 0xFF || cap == room_encounter_target) return 0;
    {
        entity_t *e = &entities[cap];
        u8 kept = e->flags & (EF_ELITE | EF_ALPHA);
        // Specialist leaders are never converted.
        e->flags &= (u8)~(EF_ELITE | EF_ALPHA);
        ok = may_convert(cap);
        e->flags |= kept;
        if (!ok) return 0;
        convert(cap, to);
        // An alpha captain keeps its alpha colour (pack_alpha.c).
        if (kept) e->palette = 0x06;
    }
    room_roster_secondary = to;
    return 1;
}

// A pair alternates two species. When neither half is 16x16 and its smaller
// half is at most three plain bodies, that whole half becomes the stage's
// first litter species and room_roster_* follows, so the room still
// alternates two species (later wave bodies arrive as the bruiser too).
static u8 promote_pair_half(u8 to) {
    u8 i, a = 0, b = 0, from;
    u8 p = room_roster_primary, q = room_roster_secondary;
    if (p == to || q == to || is_mid(p) || is_mid(q)) return 0;
    for (i = 0; i < MAX_ENTITIES; ++i) {
        entity_t *e = &entities[i];
        if (!(e->flags & EF_ACTIVE) || e->type != ENT_ENEMY) continue;
        if (e->ai_data[0] == p) a++;
        else if (e->ai_data[0] == q) b++;
        else return 0;                     // not a clean pair
    }
    if (!a || !b) return 0;
    from = (b <= a) ? q : p;
    if ((from == q ? b : a) > 3) return 0;
    for (i = 0; i < MAX_ENTITIES; ++i)
        if (entities[i].type == ENT_ENEMY && (entities[i].flags & EF_ACTIVE)
            && entities[i].ai_data[0] == from && !may_convert(i))
            return 0;
    for (i = 0; i < MAX_ENTITIES; ++i)
        if (entities[i].type == ENT_ENEMY && (entities[i].flags & EF_ACTIVE)
            && entities[i].ai_data[0] == from)
            convert(i, to);
    if (from == q) room_roster_secondary = to;
    else room_roster_primary = to;
    return 1;
}

void mid_litter_post_spawn(void) BANKED {
    u8 stage = (u8)(run_state.bosses_beaten % N_STAGES);
    u8 quota = mid_litter_quota[stage];
    u8 have = 0, made, i, n = 0, themed;
    u8 cand[MAX_ENTITIES];
    i16 last_y = 0x7FFF;
    if (!quota || !ordinary_room()) return;
    // Themed rooms first try to keep their two-species shape: a pair's
    // smaller half or a command pack's single captain becomes the stage's
    // bruiser, and the roster follows it. A brood, and a pair or pack that
    // could not promote, takes its bruisers as extra bodies below, up to
    // the quota and always leaving two of its own species (the user's call
    // on Dec 22, 2026: single-species rooms get a bruiser or two too; see
    // the spec's "Broods" section and test_procgen_variety's allowance).
    if (room_roster_kind == ROOM_ROSTER_PAIR
        && promote_pair_half(litter_species[stage][0]))
        return;
    if (room_roster_kind == ROOM_ROSTER_COMMAND
        && promote_captain(litter_species[stage][0]))
        return;
    themed = room_roster_kind != ROOM_ROSTER_MIXED;
    for (i = 0; i < MAX_ENTITIES; ++i) {
        entity_t *e = &entities[i];
        if (!(e->flags & EF_ACTIVE) || e->type != ENT_ENEMY) continue;
        if (is_mid(e->ai_data[0])) have++;
        else if (may_convert(i)) cand[n++] = i;
    }
    // A thin room (a two-body trap or puzzle pocket) keeps its smalls.
    if (have >= quota || n < 3) return;
    // A themed room keeps at least two bodies of its own species.
    if (themed && quota > have + n - 2) quota = (u8)(have + n - 2);
    for (made = have; made < quota && n; ++made) {
        // First pick: the middle candidate in slot order (spread across
        // the room's formation). Later picks: the candidate farthest in y
        // from the last one, so two 16x16 bodies rarely share sprite lines.
        u8 best = (u8)(n >> 1), k;
        if (last_y != 0x7FFF) {
            u8 far = 0;
            for (k = 0; k < n; ++k) {
                u8 d = dist8(FIX8_TO_INT(entities[cand[k]].y), last_y);
                if (d > far) { far = d; best = k; }
            }
        }
        i = cand[best];
        convert(i, litter_species[stage][made]);
        last_y = FIX8_TO_INT(entities[i].y);
        cand[best] = cand[--n];
    }
}

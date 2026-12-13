#pragma bank 33
// Banks 1-31 are full; new files live in bank 32 and up.
//
// Sun Lattice (light puzzle) guard packs (#542). The lattice's light beam
// and a basilisk's floor beam share a crystal colour on the same floor, so
// a basilisk rolled into a light-puzzle guard pack becomes the room's themed
// species. A pack whose repeated species is a capped specialist (Hex Walker,
// Zag Dart) would also be culled to its cap. Both now take an ordinary stage
// species instead of losing the body: same slot, same position, same HP and
// damage bonuses, no RNG, so procgen order is unchanged.

#include <gb/gb.h>
#include "core/types.h"
#include "content.h"
#include "game/dungeon_director.h"
#include "game/enemy_def.h"
#include "game/entity.h"
#include "game/lattice_guards.h"
#include "game/run_state.h"

/* Themed species never need a specialist's spawn-time setup (patrols,
   beams, caps), so ids 33..41 and the basilisks cannot stand in. */
static u8 guard_ok(u8 id) {
    return id < N_ENEMIES && id != ENEMY_SUN_BASILISK
        && id != ENEMY_NOX_BASILISK
        && !(id >= ENEMY_FACET_RAM && id <= ENEMY_FUSE_HURLER);
}

/* The stage's first ordinary pack species after `from` in its pool, or
   0xFF. The same species the director lets fill a brood or pair. */
static u8 filler(u8 from) {
    u8 s = run_state.bosses_beaten % N_STAGES;
    u8 n = stage_pool_n[s], start = 0, i;
    for (i = 0; i < n; ++i)
        if (stage_pool_ids[s][i] == from) { start = (u8)(i + 1); break; }
    for (i = 0; i < n; ++i) {
        u8 slot = (u8)(start + i), id;
        while (slot >= n) slot = (u8)(slot - n);
        id = stage_pool_ids[s][slot];
        if (id < ENEMY_FACET_RAM
            && id != ENEMY_BRAMBLE_SPRITE && id != ENEMY_SHARD_CRAB
            && id != ENEMY_RUNE_LANTERN && id != ENEMY_DREAD_BELL
            && id != ENEMY_RIFT_WARDEN && id != ENEMY_RIFT_CANTOR)
            return id;
    }
    return 0xFF;
}

static void retheme(u8 slot, u8 id) {
    entity_t *e = &entities[slot];
    enemy_def_t was, def;
    u8 hp_bonus, dmg_bonus;
    enemy_load_def(e->ai_data[0], &was);
    enemy_load_def(id, &def);
    hp_bonus = (u8)(e->hp - was.stats.hp);
    dmg_bonus = (u8)(e->damage - was.stats.damage);
    e->ai_data[0] = id;
    e->sprite_tile = def.sprite_set;
    if (!(e->flags & (EF_ELITE | EF_ALPHA))) e->palette = def.palette;
    e->hp = (u8)(def.stats.hp + hp_bonus);
    e->damage = (u8)(def.stats.damage + dmg_bonus);
    if (def.ai_kind == AI_COUNTER_GUARD || def.ai_kind == AI_SUMMONER)
        e->state = 0;
    e->hitbox = (id == ENEMY_FLUTTERBAT) ? (u8)0xAA
        : (id == ENEMY_CINDER_MAW) ? (u8)0x8D
        : (id == ENEMY_STONE_SENTINEL || id == ENEMY_ORC
            || id == ENEMY_BOMBER || id == ENEMY_WARLOCK) ? (u8)0xDD
        : (u8)((6 << 4) | 6);
}

/* Per-room species caps applied at procgen's pick, in an ordinary stage
   1-2 room (stage 3+ and the Riftwild are unchanged):
     #1010  Facet Ram  2   each draw rolls its own species, so stage 1's
                           room 10 could open with four 30-HP rear-armoured
                           bodies;
     #1025  Hornet     6 (4 on Easy)  a brood roster names one species for
                           every body, so stage 1's room 3 opened as 18
                           Hornets (11 on Easy) and the pilot stalled.
   A body past its cap becomes the stage's ordinary pack species, the same
   filler #641's capped_keep_body uses (a Blue Crawler in stage 1). The
   swap follows the same roll, so the RNG stream and head count hold.
   CAPPED_PICK_RESET starts a room's count. */
static u8 cap_rams, cap_hornets;

u8 capped_pick(u8 eid) BANKED {
    u8 *n, cap;
    if (eid == CAPPED_PICK_RESET) {
        cap_rams = cap_hornets = 0;
        return eid;
    }
    if (run_state.bosses_beaten >= 2 || run_state.world_mode) return eid;
    if (eid == ENEMY_FACET_RAM) {
        n = &cap_rams;
        cap = 2;
    } else if (eid == ENEMY_HORNET) {
        n = &cap_hornets;
        cap = RUN_IS_EASY() ? 4 : 6;
    } else return eid;
    if (*n < cap) {
        (*n)++;
        return eid;
    }
    cap = filler(eid);
    return cap == 0xFF ? eid : cap;
}

void lattice_keep_guards(void) BANKED {
    u8 from = room_roster_primary, to, i;
    if (room_roster_kind == ROOM_ROSTER_MIXED || guard_ok(from)) return;
    to = filler(from);
    if (to == 0xFF) return;
    room_roster_primary = to;
    for (i = 0; i < MAX_ENTITIES; ++i) {
        entity_t *e = &entities[i];
        if ((e->flags & EF_ACTIVE) && e->type == ENT_ENEMY
            && e->ai_data[0] == from)
            retheme(i, to);
    }
}

u8 lattice_retheme_basilisk(u8 slot) BANKED {
    u8 id = room_roster_primary;
    if (!guard_ok(id)) id = filler(id);
    if (id == 0xFF) return 0;
    retheme(slot, id);
    return 1;
}

/* Any room (#641): a body past its specialist's cap (two Zag Darts, three
   Hex Walkers, ...) becomes the stage's next ordinary pack species instead
   of dying, so a Brood or Pair of a capped specialist keeps its population.
   Same slot, position and bonuses; no RNG. Returns 0 if the stage has no
   filler (the caller then drops the body as before). */
u8 capped_keep_body(u8 slot) BANKED {
    u8 id = filler(entities[slot].ai_data[0]);
    if (id == 0xFF) return 0;
    retheme(slot, id);
    return 1;
}

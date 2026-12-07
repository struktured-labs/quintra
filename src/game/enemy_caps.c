#pragma bank 33

#include <gb/gb.h>
#include "core/types.h"
#include "content.h"
#include "game/entity.h"
#include "game/enemy_caps.h"
#include "game/enemy_new_ai.h"

static u8 enemy_room_cap(u8 id) {
    switch (id) {
    case ENEMY_VEIL_MAGUS:  return ENEMY_CAP_VEIL_MAGUS;
    case ENEMY_ZAG_DART:    return ENEMY_CAP_ZAG_DART;
    case ENEMY_HEX_WALKER:  return ENEMY_CAP_HEX_WALKER;
    case ENEMY_VAULT_HAND:  return ENEMY_CAP_VAULT_HAND;
    case ENEMY_BANE_BRUTE:  return ENEMY_CAP_BANE_BRUTE;
    case ENEMY_FUSE_HURLER: return ENEMY_CAP_FUSE_HURLER;
    default:                return 0xFF;
    }
}

static u8 is_basilisk(u8 id) {
    return id == ENEMY_LEYBEAM || id == ENEMY_SUN_BASILISK
        || id == ENEMY_NOX_BASILISK;
}

u8 enemy_cap_reached(u8 id) BANKED {
    u8 i, n = 0, cap = enemy_room_cap(id);
    u8 basilisk = is_basilisk(id);
    // basilisk_setup keeps one basilisk of any kind per room.
    if (basilisk) cap = ENEMY_CAP_BASILISKS;
    if (cap == 0xFF) return 0;
    // A Vault Hand is removed outright where it may not act (entry cell,
    // shops, towns, boss rooms).
    if (id == ENEMY_VAULT_HAND && !vault_hand_may_act()) return 1;
    for (i = 0; i < MAX_ENTITIES; ++i) {
        u8 other;
        if (!(entities[i].flags & EF_ACTIVE) || entities[i].type != ENT_ENEMY)
            continue;
        other = entities[i].ai_data[0];
        if (basilisk ? is_basilisk(other) : other == id) n++;
    }
    return n >= cap;
}

// A whole brood of heavy ring casters would erase the readable gaps that
// make those specialists interesting. Bramble Sprites are lane-shaping orbit
// fighters that can shelter one another behind generated cover, while the
// Shard Crab's bait-and-counter contract becomes a tedious melee wall when
// every minion owns it. They may still lead one Command pack or appear at
// their authored weight in Mixed rooms; only the repeated primary/paired
// species slots exclude them.
u8 enemy_can_fill_room(u8 id) BANKED {
    return id != ENEMY_BRAMBLE_SPRITE
        && id != ENEMY_SHARD_CRAB
        && id != ENEMY_FACET_RAM
        && id != ENEMY_RUNE_LANTERN
        && id != ENEMY_DREAD_BELL
        && id != ENEMY_RIFT_WARDEN
        && id != ENEMY_RIFT_CANTOR
        && id != ENEMY_VEIL_MAGUS
        && id != ENEMY_VAULT_HAND
        && id != ENEMY_BANE_BRUTE
        && id != ENEMY_LEYBEAM
        && id != ENEMY_SUN_BASILISK
        && id != ENEMY_NOX_BASILISK
        && id != ENEMY_FUSE_HURLER
        && id != ENEMY_ZAG_DART
        && id != ENEMY_HEX_WALKER
        && id != ENEMY_BUBBLE;
}

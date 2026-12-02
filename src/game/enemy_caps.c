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

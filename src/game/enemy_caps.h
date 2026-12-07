#ifndef QUINTRA_GAME_ENEMY_CAPS_H
#define QUINTRA_GAME_ENEMY_CAPS_H

// Per-room population caps for the heavy new-monster species. The post-spawn
// pass (enemy_new_ai.c) culls bodies beyond these; the dungeon director reads
// the same numbers so it substitutes a fill species instead of spawning bodies
// that would be culled straight away and leave the room under-populated.
#define ENEMY_CAP_VEIL_MAGUS   2
#define ENEMY_CAP_ZAG_DART     2
#define ENEMY_CAP_HEX_WALKER   3
#define ENEMY_CAP_VAULT_HAND   1
#define ENEMY_CAP_BANE_BRUTE   1
#define ENEMY_CAP_FUSE_HURLER  2
#define ENEMY_CAP_BASILISKS    1   // Leybeam + Sun + Nox, shared

#include "core/types.h"

// 1 when `id` is a capped species and the room already holds its cap.
u8 enemy_cap_reached(u8 id) BANKED;

// 0 for species kept out of brood/pair fill slots (see enemy_caps.c).
u8 enemy_can_fill_room(u8 id) BANKED;

#endif

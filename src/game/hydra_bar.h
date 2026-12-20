#ifndef QUINTRA_GAME_HYDRA_BAR_H
#define QUINTRA_GAME_HYDRA_BAR_H
// The Blood Hydra's boss bar v2 pieces (#1584), on top of its huge coil
// fight (hydra_huge.c): Bloodtide (its Doom Strike), Blood Rain and the
// wall vents (boss_floor), and Hydralings from the withered heads' stumps.
// Spec: docs/superpowers/specs/2026-12-19-boss-bar-v2.md
#include <gb/gb.h>
#include "core/types.h"
#include "game/entity.h"

#define HB_ISLAND 4              // a dry island's side (tiles)
#define HB_ISLANDS 3
#define HB_ISLAND_Y 10           // the islands' top row
#define HB_DOOM_OMEN 180         // Easy x1.4 (boss_doom_begin_len)
#define HB_DOOM_AT 400           // frames into the act before the first
#define HB_DOOM_AT2 1400         // Act IV's second
#define HB_RAIN_EVERY 220        // Blood Rain, Acts II-IV
#define HB_VENT_EVERY 250        // a wall vent, Acts III-IV
#define HB_ADDS 2

extern u8 hb_force;              // tests: 1 erupt now; 0xFF no doom, tiles or adds
extern u8 hb_dooms;

// Every Hydra tick, from hydra_huge_tick. Returns 1 while the omen runs
// (the heads start no strike).
u8 hydra_bar_tick(entity_t *core) BANKED;

#endif

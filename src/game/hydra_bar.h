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
#define HB_RAIN_EVERY 220        // Blood Rain, Acts II-IV (40 less in IV)
#define HB_RAIN_REST  110u       // more in the Normal campaign, #1909: most of what
                                 // an average player lost there was the floor
#define HB_RAIN_FURY  120u       // and while he is furious
#define HB_VENT_EVERY 250        // a wall vent, Act IV (#1909: was III too)
#define HB_ADDS 2
// #1659: the campaign Hydra's HP (it took 67 from colossus_spawn_hp and fell
// in a median 18 s, 36/40 average-tier wins). Easy keeps HY_EASY_HP_PCT of
// it; Boss Rush and the post-win descent keep what the spawn gave.
#ifndef HY_HP
#define HY_HP 255
#endif
#ifndef HY_EASY_HP_PCT
#define HY_EASY_HP_PCT 85u        // 30 was 24 s; now 57
#endif
// Normal campaign: HP the core regains at each act, up to its latched max
// (the length knob; boss-length rule: phase HP, never hero damage).
#ifndef HY_PHASE_HP
#define HY_PHASE_HP 192      // #1823: a full bar at every act, the most it can do
#endif

extern u8 hb_force;              // tests: 1 erupt now; 0xFF no doom, tiles, adds or act refill
extern u8 hb_close;              // #1659: heads within 40 px of the hero
extern u8 hb_dooms;

// Every Hydra tick, from hydra_huge_tick. Returns 1 while the omen runs
// (the heads start no strike).
u8 hydra_bar_tick(entity_t *core) BANKED;
// The volley beat (enemy_boss_volley.c): fires and returns its pause.
u8 hydra_volley(entity_t *e) BANKED;
// At spawn (colossus_body_spawn): the campaign HP above.
void hydra_bar_hp(entity_t *core) BANKED;

#endif

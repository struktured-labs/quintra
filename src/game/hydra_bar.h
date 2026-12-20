#ifndef QUINTRA_HYDRA_BAR_H
#define QUINTRA_HYDRA_BAR_H
// The Blood Hydra's boss bar v2 (#1584): head pools (a head withers early
// under focused fire), the Bloodtide Doom Strike, blood pools under the
// stumps, south-wall vents and Hydralings. hydra_huge.c keeps the coil, the
// heads and their strikes. Spec:
// docs/superpowers/specs/2026-12-20-blood-hydra-overhaul.md
#include <gb/gb.h>
#include "core/types.h"
#include "game/entity.h"

// The campaign core's HP (#1584): the shared stage share left the Hydra 67
// HP, which an average hero burned in 12 s on main (stage-8 arena, 37/40
// average-tier wins). Easy keeps HY_EASY_HP_PCT of it; Boss Rush and the
// post-win descent keep what colossus_spawn_hp gave it.
#define HY_HP 255
#define HY_EASY_HP_PCT 30u
// A head's pool: core damage it soaks before it withers early (Easy half).
#define HY_HEAD_HP 40
// Normal: HP the core regains at each act (the length knob, #1444).
#define HY_PHASE_HP 192
// Bloodtide: HY_DOOM_AFTER ticks into Acts II-IV with no head striking,
// never within HY_DOOM_GAP (20 s) of the last.
#define HY_DOOM_AFTER 360u
#define HY_DOOM_GAP 1200u
// The islands (tiles). The omen picks the farthest one within
// HY_ISLE_REACH px of the hero's feet; the south one is within 80 px of
// every feet cell, so one always qualifies.
#define HY_ISLES 3
#define HY_ISLE_REACH 88   // 3/4 of the omen at the slowest walk (SPD 4: 0.8 px a frame), 8-way
// Blood pools under the stumps: re-poured every HY_POOL_EVERY ticks.
#define HY_POOL_LIVE 180
#define HY_POOL_EVERY 300u
// Easy's pool lasts 60 warn + 270 live: its re-pour waits past that, so two
// stumps' pools never overlap a generation and fill the floor's 4 slots.
#define HY_POOL_EVERY_EASY 360u
// South-wall vents, Acts III-IV.
#define HY_VENT_EVERY 360u
#define HY_VENT_LIVE 60
// Hydralings: HY_LINGS an act at most, one per HY_LING_EVERY ticks.
#define HY_LINGS 2
#define HY_LING_EVERY 420u
#define HY_LING_HP 8

extern u8 hy_head_hp[3];      // each head's pool
extern u8 hy_doom;            // 0 none, 1 the omen, 2 the recover
extern u8 hy_isle;            // the omen's island (index)
extern u8 hy_hit_head;        // the head the last landed shot touched (0xFF none)
extern u8 hy_lings_risen;     // Hydralings this act
extern u8 hy_depth[3];        // each head's strike depth, read as its tell starts
extern u8 hy_close;           // a bit a head whose mouth is within 40 px of the hero
extern const u8 hy_isle_x[HY_ISLES], hy_isle_y[HY_ISLES];
extern const u8 hy_isle_w[HY_ISLES], hy_isle_h[HY_ISLES];

// hydra_huge_spawn: a fresh fight.
void hydra_bar_spawn(entity_t *core) BANKED;
// colossus_body_spawn, after the stage's HP share: the campaign HP.
void hydra_bar_hp(entity_t *core) BANKED;
// boss_phase_tick, every tick (stagger included). Returns 1 while the
// Bloodtide holds the coil (omen and recover): no volley, no new strike.
u8 hydra_bar_tick(entity_t *core) BANKED;
// hydra_huge_stamp: the room redrew the background (Pack close, resume).
void hydra_bar_stamp(void) BANKED;
// combat.c: the kill.
void hydra_bar_fall(void) BANKED;

#endif

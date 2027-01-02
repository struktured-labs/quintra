#ifndef QUINTRA_GAME_WILL_H
#define QUINTRA_GAME_WILL_H

#include <gb/gb.h>
#include "core/types.h"

// At SPD 5, each tier takes another 3/4/5/6 exposed seconds.
#define WILL_MAX 90
#define WILL_NEXT_MAX (WILL_MAX + 30 * player.will_level)
#define WILL_LEVEL_CAP (1 + (player.waygear_owned & 1) \
    + ((player.waygear_owned >> 1) & 1) + ((player.waygear_owned >> 2) & 1))

void will_bank_charge(void) BANKED;
void will_charge_tick(void) BANKED;
extern u8 will_charge_fraction;

// B is each champion's dependable tactical verb, not another claimant on the
// MP/Will hoarding economy.  These class-shaped bases are shortened further by
// run-earned SPD; A+B and Oath Arts retain MP as their separate magic ladder.
#define SIGNATURE_CD_WOLFKIN 72
#define SIGNATURE_CD_SAURAN  90
#define SIGNATURE_CD_CORVIN   54
#define SIGNATURE_CD_PICSEAN 120
#define SIGNATURE_CD_VESPINE  72
#define SIGNATURE_CD_MIN      36

// Corvin's B marks one live foe instead of duplicating Murderstorm's fan.
// Combat reads these two bytes directly on its existing collision pass.
#define WILL_CORVIN_MARK_BONUS 1
extern u8 will_corvin_mark_slot;
extern u8 will_corvin_mark_ticks;
extern u8 will_corvin_mark_damage;

// Howl remains an eight-way crowd burst, but at most three of those blades
// may multiply against one Colossus. Ordinary enemies keep the full ring.
#define WILL_HOWL_GIANT_HIT_CAP 3
extern u8 will_howl_giant_hits;
void will_howl_clear_nearby_shots(void) BANKED;

// Vespine's B is a short rotating swarm rather than another instantaneous
// forward fan. The room only pays the banked update while this byte is live.
#define VESPINE_SWARM_TICKS 97   // a full Swarm
extern u8 will_vespine_swarm_ticks;
extern u8 will_vespine_swarm_dir;
extern u8 will_vespine_swarm_damage;

// Heat of the Will gauge for B tools. 0..3, read not spent.
// Aligns with the HUD digit + 3-segment bar.
u8 will_b_tier(void) BANKED;

// Launch the active champion's full-Will art. The held A weapon still
// shapes ordinary fire, but a merchant trade or floor swap cannot replace
// the authored signature. Returns nonzero only if at least one gameplay
// hitbox could be allocated, so a saturated entity table never silently
// steals the charge.
u8 will_fire_max(u8 weapon_index, u8 dir, u8 damage) BANKED;
// 1 when the ordinary A strike would flip a puzzle target (a Prism Toggle
// orb, a Helio Vane; Law switches and phase plates for a lightning shot):
// will_fire_max then leaves A to it (#2063, strike_guard.c).
u8 will_strike_target_near(u8 dir) BANKED;
// Invoke the active champion's distinct B verb. Returns nonzero when the
// signature committed a real defensive, marked-target, or swarm effect.
u8 will_fire_signature(u8 dir, u8 damage) BANKED;
// Begin the class-tuned, SPD-scaled cooldown after a successful signature.
void will_begin_signature(void) BANKED;

#endif

#ifndef QUINTRA_HEXA_DOOM_H
#define QUINTRA_HEXA_DOOM_H
// Hexa Dragmar's Doom Strike, the Six-fold Breath (#1586). Spec:
// docs/superpowers/specs/2026-12-24-hexa-sixfold-breath.md
//
// Once in the second and third phases and once with the heart open: the
// hatchlings go back into their heads, every head opens its mouth on the
// hero's quarter, and only the coil's open loop round the heart stays calm.
// The nearest head has the spotlight and lies open (#1818, hexa_heads.h).
// Struck hard enough in the omen, its lane shuts, and the calm spreads from the
// loop out to that head. A head that is out has no lane.
#include <gb/gb.h>
#include "core/types.h"
#include "game/spawn_reach.h"

#define HD_X0 13                 // the open loop (cells): 13..19 x 12..18
#define HD_Y0 12
#define HD_SIDE 7
#define HD_OMEN 210              // ticks (Easy: 255, the most it can be)
#define HD_LANE_HP 8             // the spotlit head, 3 a hit at most
#define HD_LANE_EASY_HP 5
#define HD_AT 900                // ticks into a phase
#define HD_AT_HEART 300          // ticks after the heart opens
#define HD_GAP 1200              // never sooner after the last one

// The shared Doom's state byte (boss_doom.h): 0 idle, 1 omen, 2 recovery.
#define HEXA_DOOM_STATE (SCRATCH_DOOM[0])

extern u8 hexa_lane_hp;          // the spotlit head's, 0: its lane is shut
extern u8 hexa_doom_force;       // tests: 1 begin now, 0xFF never

void hexa_doom_reset(void) BANKED;
// Once a boss tick, after the phase rules. 1 while it holds every other
// attack (the omen and the recovery).
u8 hexa_doom_tick(void) BANKED;
// The spotlit head took dmg in the omen, its lane still open.
void hexa_doom_hit(u8 dmg) BANKED;
// Head k's lane is shut: the calm reaches past it.
void hexa_doom_shut(u8 k) BANKED;
// Its parts, in other banks: the first tick, and one lane's spark.
void hexa_doom_begin(void) BANKED;
void hexa_doom_lane(u8 t) BANKED;

#endif

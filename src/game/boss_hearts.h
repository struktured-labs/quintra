#ifndef QUINTRA_GAME_BOSS_HEARTS_H
#define QUINTRA_GAME_BOSS_HEARTS_H

#include <gb/gb.h>
#include "core/types.h"

// #2011: hearts that drop during a boss fight come out of one budget a fight,
// whoever drops them (a minion's roll, an elite's recovery, a Kilnback, a
// broken idol, a phase's gift). The boss's own spoils when he falls are not
// counted: pickup_boss_spoils lifts the budget (BOSS_HEARTS_OFF) first.
#ifndef BOSS_HEARTS_NORMAL
#define BOSS_HEARTS_NORMAL 3
#endif
#ifndef BOSS_HEARTS_EASY
#define BOSS_HEARTS_EASY 5
#endif

#define BOSS_HEARTS_OFF 0xFFu   // the fight is over: nothing is counted

// Hearts dropped this fight. Counted, not a countdown, so the budget follows
// the difficulty as it stands.
extern u8 boss_hearts_used;
u8   boss_hearts_fight(void) BANKED;     // a boss fight is on
void boss_hearts_reset(void) BANKED;     // every room entry: none used
u8   boss_heart_capped(void) BANKED;     // live fight and the budget is spent
void boss_heart_used(void) BANKED;       // a heart (or a stacked heal) dropped
void boss_heart_refund(void) BANKED;     // a dropped heart taken back unseen

#endif

#ifndef QUINTRA_UNNAMER_REFUSE_H
#define QUINTRA_UNNAMER_REFUSE_H
// The Refusal (#1910): as Act III and Act IV begin, The Unnamer shuts himself
// in a ring of shards. Nothing gets through it. He throws an orb (the kit's
// pearl) that any hero bats back with a timed A; he sends it back faster, and
// the last return breaks the ring and leaves him open. Not in the post-win
// descent. Spec: docs/superpowers/specs/2026-12-28-unnamer-refusal.md
#include <gb/gb.h>
#include "core/types.h"
#include "game/entity.h"

// States (rf_state).
#define RF_NONE   0
#define RF_WAIT   1              // due, but a rush rally's ward is up
#define RF_GATHER 2              // the ring closes
#define RF_TELL   3              // an orb is coming
#define RF_ORB    4              // it flies, at the hero or home
#define RF_DONE   5              // broken: open, and over on the next tick

#define RF_GATHER_TICKS 48
#define RF_TELL_TICKS   28
#define RF_REEL_TICKS   210      // open after the ring breaks
#define RF_NEAR         56u      // he throws from no nearer than this
#define RF_MISSES       3        // misses until the next return is the last
#define RF_GIVES_UP     6        // and until the ring falls by itself

extern u8 rf_state;

void unnamer_refuse_reset(void) BANKED;
// An act begins: shut the ring in Acts III and IV. 1 if it will.
u8 unnamer_refuse_begin(entity_t *e) BANKED;
// Every tick. 1 while it holds him; 2 on the tick it ends.
u8 unnamer_refuse_tick(entity_t *e) BANKED;
// 1 while his ring turns everything away.
u8 unnamer_shut(u8 j) BANKED;
// Shot i on him while the ring is shut: spent, with a clink. 1 if so. An orb
// the hero batted passes.
u8 unnamer_reject(u8 i, u8 j) BANKED;
// A batted orb reached him (bullet_home.c): 1 sent back, 0 it breaks the ring.
u8 unnamer_batted(entity_t *e) BANKED;
#endif

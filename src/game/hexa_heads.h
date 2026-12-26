#ifndef QUINTRA_HEXA_HEADS_H
#define QUINTRA_HEXA_HEADS_H
// Hexa Dragmar's heads can be shot down (#1818). Spec:
// docs/superpowers/specs/2026-12-25-hexa-heads.md
//
// One standing head is the challenger: it summons its own hatchlings, a turn
// each. Its brood cleared, it lies open for a while. Shot down it is out for
// good (hexa_limb_state HEXA_LIMB_BROKEN); missed, it wakes and the turn passes
// on. All five out, the heart opens.
#include <gb/gb.h>
#include "core/types.h"
#include "game/entity.h"

#define HEXA_NO_HEAD 0xFF
#define HEXA_HEAD_HP 24          // a head's, 3 a hit at most
#define HEXA_OPEN_TICKS 210      // a head lies open, once it is drawn so
#define HEXA_OPEN_EASY_TICKS 255
#define HEXA_WAKE_TICKS 60       // the last of them: its stars flicker

extern u8 hexa_head_hp[5];
extern u8 hexa_head_open;        // the open head, or HEXA_NO_HEAD
extern u8 hexa_head_t;           // ticks it still lies open
extern u8 hexa_heads_out;        // how many are out
extern u8 hexa_heads_busy;       // 1: a head opens, lies open or breaks; no
                                 // other attack starts (the Breath aside)

// The fight begins: every head whole. Returns the boss bar's maximum.
u8 hexa_heads_reset(void) BANKED;
// Once a boss tick, first. `e` is the core: its HP is the bar's.
void hexa_heads_tick(entity_t *e) BANKED;
// A spotlight turn begins: the challenger (picked if there is none) summons.
// Returns it, or HEXA_NO_HEAD once the heart is open.
u8 hexa_heads_turn(void) BANKED;
// A hit on the open head: the damage it takes.
u8 hexa_head_hit(u8 dmg) BANKED;
// The Six-fold Breath's omen opens head k, until the strike.
void hexa_heads_omen(u8 k) BANKED;
// The sanctum has just been painted whole (a Pack visit): the open head and
// the broken faces go over it.
void hexa_heads_repaint(void) BANKED;

#endif

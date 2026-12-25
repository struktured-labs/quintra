#ifndef QUINTRA_GAME_BRIAR_BAR_H
#define QUINTRA_GAME_BRIAR_BAR_H
// Briar Crown's boss bar v2 pieces (#1579), banked apart from
// briar_crown.c (bank 51 is shared and filling): Crown of Thorns (its Doom
// Strike) and Bramble Creep (Act IV; #1726). The snakelets are briar_fx.c's
// and briar_crown.c owns the fight.
// Briar is the boss_overlay host, so Bramble Creep keeps its own few bytes
// (WRAM) instead of boss_floor's tables. Spec:
// docs/superpowers/specs/2026-12-19-boss-bar-v2.md
#include <gb/gb.h>
#include "core/types.h"
#include "game/entity.h"

#define BB_ROSE 3                // a rose patch's side (tiles)
#define BB_DOOM_OMEN 180         // Easy x1.4 (boss_doom_begin_len)
#define BB_OPEN 90               // the crown stands open after the strike
#define BB_CREEPS 2              // Bramble Creep bands at once (Act IV)
#define BB_CREEP_WARN 48         // dry twigs before the thorns go live
#define BB_CREEP_HOLD 180        // live thorns, then they recede
#define BB_CREEP_EVERY 240       // frames between creeps (Act IV 180)
#define BB_CREEP_ALONG 10        // a band's length along its wall
#define BB_CREEP_DEEP 6          // a band's deepest reach from its wall

// Creep phases (bb_phase[k]).
#define BBC_NONE   0
#define BBC_WARN   1             // dry twigs painted from the wall out
#define BBC_GROW   2             // the twigs turn to live thorn, wall first
#define BBC_HOLD   3
#define BBC_RECEDE 4             // the floor comes back, front first

extern u8 bb_force;              // tests: 1 the next constrict's end erupts;
                                 // 0xFF: no eruption, creep or adds
extern u8 bb_dooms;              // eruptions this act
extern u8 bb_rose_tx[2], bb_rose_ty[2];   // the last omen's rose patches
extern u8 bb_phase[BB_CREEPS];
extern u8 bb_side[BB_CREEPS];    // 0 N, 1 S, 2 W, 3 E
extern u8 bb_creep_t;            // tests: frames to the next creep

void briar_bar_reset(void) BANKED;
// The act changed: any omen stops, bands recede, the adds go.
void briar_bar_act(void) BANKED;
// A constrict ended (where Act II+ lunges): erupt now instead?
u8 briar_bar_doom_due(void) BANKED;
// Crown of Thorns' omen: two rose patches clear of the hedge and the crown
// are safe; returns 0 if none fit (the crown lunges as before).
u8 briar_bar_doom_begin(entity_t *e) BANKED;
// Every crown tick: the doom, the creep. Returns boss_doom_tick.
u8 briar_bar_tick(entity_t *e) BANKED;
// A ripe bud popped in the omen: the thorns wilt (no strike).
void briar_bar_wilt(void) BANKED;
void briar_bar_repaint(void) BANKED;
// The kill: everything back at once.
void briar_bar_off(void) BANKED;
// 1 if the hero's feet are on live thorn, by what the screen shows (the throw
// off the hedge, enemy_serpent_tail.c, never lands there).
u8 briar_on_thorn(void) BANKED;

#endif

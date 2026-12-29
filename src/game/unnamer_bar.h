#ifndef QUINTRA_GAME_UNNAMER_BAR_H
#define QUINTRA_GAME_UNNAMER_BAR_H
// The Unnamer's boss bar v2 pieces (#1585), on top of its shared large-boss
// fight (enemy_boss_volley.c case 8, finale_acts.c). World Collapse already
// names one safe corner; once an act (twice in Act IV) it becomes the Doom
// Strike, the one-heart rule. Falling Stars and Void Rifts (boss_floor) and
// Void Halo adds round it out. Spec:
// docs/superpowers/specs/2026-12-19-boss-bar-v2.md
#include <gb/gb.h>
#include "core/types.h"
#include "game/entity.h"

#define UB_CORNER 5              // the safe corner's side (tiles)
#define UB_STARS_EVERY 200       // Falling Stars, Acts II-IV
#define UB_RIFT_EVERY 255        // a Void Rift, Acts III-IV
// What each of its bullets deals (#1766), as the old shots did. #1872: 1 in
// the campaign's full fight on Normal, where the marked attacks (World
// Collapse, the ring, the Event Horizon) keep their price: a player who reads
// the marks wins, not only one with fast eyes.
#define UB_BULLET 3
#ifndef UB_BULLET_FULL
#define UB_BULLET_FULL 1
#endif
// #1872, Normal campaign: health he takes back at each act, up to his full.
#ifndef UB_PHASE_HP
#define UB_PHASE_HP 80
#endif
// #1910: less from Sauran, whose hits take twice as long to undo it.
#ifndef UB_PHASE_HP_SAURAN
#define UB_PHASE_HP_SAURAN 45
#endif
#ifndef UB_PHASE_HP_VESPINE
#define UB_PHASE_HP_VESPINE 45     // #1910: Vespine won in 6 min; 4 at 45
#endif
#ifndef UB_PHASE_HP_RUSH
#define UB_PHASE_HP_RUSH 8       // #1910
#endif
#define UB_ADDS 2                // Void Halos alive at once

extern u8 ub_force;              // tests: 1 the next Collapse is the doom; 0xFF none, no tiles, adds or act health
extern u8 ub_dooms;              // dooms this act

// Every Unnamer tick (enemy_ai.c, the large-boss path).
void unnamer_bar_tick(entity_t *e) BANKED;
// World Collapse begins with safe corner k (0..3): returns 1 if this one is
// the Doom Strike (its omen started), and the caller times the blast by
// boss_doom_left().
u8 unnamer_bar_collapse(entity_t *e, u8 k) BANKED;
u8 unnamer_bullet(void) BANKED;     // the bullets' damage in this fight
// At the blast: 1 if the doom owns its damage (the caller deals none).
u8 unnamer_bar_owns_blast(void) BANKED;

#endif

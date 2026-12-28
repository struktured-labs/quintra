#ifndef QUINTRA_GAME_DUEL_H
#define QUINTRA_GAME_DUEL_H
// The Solmar duel (#1915): a hero-sized rival who borrows the heroes' attacks.
// Spec: docs/superpowers/specs/2026-12-28-solmar-duel.md
//
// He is a Colossus core (ENEMY_STONE_SENTINEL, the giant bit) with a skin of his
// own, as Hexa Dragmar is: his tick, his picture, his contact and the shots that
// meet him are this module's. He has hits, not health: a clean hit is one,
// whatever the hero's ATK. The entity's hp is DUEL_HP_UNIT a hit, for the bar.
#include <gb/gb.h>
#include "core/types.h"
#include "game/entity.h"

#define DUEL_SKIN     10
#define DUEL_HITS     24         // an act of the secret duel; Easy half
#define DUEL_HP_UNIT   8
#define DUEL_HIT_CAP   3         // between two of his attacks

// What he is doing. Tests and the pilot parse these lines.
#define DU_BOW    0              // the greeting: nobody can be hurt
#define DU_WALK   1
#define DU_DASH   2              // the heroes' own: 20 px in six frames
#define DU_RAISE  3              // the sword is up, its reach is on the floor
#define DU_SWING  4
#define DU_REST   5              // winded: the hero's turn
#define DU_CLASH  6              // the blades met: both step back
#define DU_FALL   7

#define DUEL_BOW_TICKS   90
#define DUEL_RAISE       48      // 21 to react, 17 px at the slowest 0.8 px a tick
#define DUEL_RAISE_EASY  72
#define DUEL_SWING_TICKS 12
#define DUEL_REST        60
#define DUEL_REACH       28      // px from his middle to the hero's
#define DUEL_CLASH_LATE   8      // a hero's blade this late in the raise meets his
#define DUEL_DASH_CD     30      // STAGE_PERK_DASH_CD's own
#define DUEL_HURT         2      // half-hearts a sword costs (Easy 1)

extern u8 duel_pending;          // the title's DOWN and B: class select's run is his
extern u8 duel_on;               // this run is the duel: no save, no other room
// Bytes for tests and the pilot: duel_state, its ticks, his facing (dir4: 0 N,
// 1 E, 2 S, 3 W), where he stands (px), hits left.
extern u8 duel_state, duel_t, duel_face, duel_x, duel_y, duel_hits;

// run_init: the pending duel begins, or an ordinary run.
void duel_run_init(void) BANKED;
// room_enter: the arena, its seal over the drawn room, and the seal again when
// the Pack closes.
void duel_room_enter(void) BANKED;
void duel_stamp(void) BANKED;
// boss_tick, for his core.
void duel_tick(entity_t *core) BANKED;
// large_boss.c: his four sprites, his blade and its reach from oam on.
u8 duel_draw(u8 oam) BANKED;
// large_boss.c, a hero shot: 0 it goes on, 2 it is spent on him. The hit is his
// already.
u8 duel_shot(entity_t *shot, u8 i) BANKED;

#endif

#ifndef QUINTRA_GAME_MINIBOSS_NET_H
#define QUINTRA_GAME_MINIBOSS_NET_H
// Mini-bosses that cannot be cheesed (#1928).
//
//   the walk   round whatever stands between it and the hero.
//   the warp   a mini-boss that has come no nearer for NET_STUCK ticks and is
//              being hurt blinks, marks a spot beside or behind the hero for
//              NET_WARN ticks, and goes there. Not again for NET_REST. A wall can
//              hold it, and so can the hits themselves: each pushes it back as far
//              as it walks in 9 to 15 ticks (#1974).
//   the lob    a hero who keeps within CAMP_BOX of one spot, out of its reach, is
//              answered over any wall: a ring on the spot for LOB_WARN ticks, the
//              last LOB_FLY with the ball in the air. CAMP_T to get there,
//              which is much shorter for one who keeps firing.
//
// A hero fighting close (NET_CLOSE) is none of this module's business; one whose
// weapon shoots is close only at NET_NEAR.
#include <gb/gb.h>
#include "core/types.h"
#include "game/entity.h"

#define NET_STUCK 45u      // ticks without coming nearer
#define NET_BOX   12u      // px round a wall that count for something
#define NET_HURT  90u      // ticks since its health last fell
#define NET_CLOSE 36u      // px on both axes: a close fight
#define NET_NEAR  24u      // the same for a hero who shoots
#define NET_CLEAR 28u      // it never lands nearer the hero than this
#define NET_WARN  36u      // 21 to see it, and a step
#define NET_GRACE 40u      // ticks after landing before it attacks
#define NET_REST  300u     // ticks from one to the next
#define NET_RETRY 60u      // when the hero stood on the mark

#define CAMP_BOX  14u      // px either way
#define CAMP_T    480u     // a tick counts 2, or 5 while firing: 4 seconds or 1.6
#define LOB_WARN  48u
#define LOB_FLY   28
#define LOB_R     7u       // half its 14 px strike
#define LOB_AGAIN 240u     // of CAMP_T is behind you when one lands

// #1996: the lob for a Colossus (boss_camp_tick). Only firing counts, 5 a tick:
// BOSS_CAMP_T is about a second of it. One that lands leaves BOSS_LOB_AGAIN
// behind; so does a new camp within BOSS_LOB_NEAR px of the last ring, less
// than BOSS_LOB_NEAR_T ticks after it landed.
#define BOSS_CAMP_T     300u
#define BOSS_LOB_AGAIN  150u
#define BOSS_LOB_NEAR   24u
#define BOSS_LOB_NEAR_T 240u
#define BOSS_LOB_DMG    2u   // boss_phase.c's area strike hurts 2 too
// The Colossi it answers, by skin (ai_data[2]): the Blood Hydra (7), and
// Harkstone (0, only its own stone: skin 0 is every giant's default) and the
// Briar Crown (1), the two early bosses a camper still beat (lane 6, #1996).
// The Sun Golem (6) too, with a ring that only moves the hero (below), and
// it pauses for his Solar Grid.
// A compare, not a mask: SDCC shifts `1u << skin` in a loop, and every
// Colossus pays this each frame (test_arena_frame_time.py, #1075).
#define BOSS_CAMPS(skin) ((skin) == 7 || (skin) <= 1u || (skin) == 6)
// Harkstone's and the Briar Crown's ring hits with the boss's own hit
// (e->damage: HK_HIT, BR_HIT), not BOSS_LOB_DMG: a stage-1 hero has 6 to 10 HP.
#define BOSS_LOB_OWN_HIT(skin) ((skin) <= 1u)
// The Sun Golem's ring lands with no strike (#1996): with #1997's harder hits a
// ring that hurt cost the average tier its fights (6 of 20 to 0 or 1, dead at
// about 145 s, whatever his HP); it still moves a camper off its spot.
#define BOSS_LOB_HARMLESS(skin) ((skin) == 6)

// OBJ tiles 108..111, bank 1: no mini-boss room has anything there (the Wardens'
// art ends at 103, the stone guardians have 104..107, Rex's room loads its own).
#define NET_TILE_MARK   108u
#define NET_TILE_BALL   109u
#define NET_TILE_SHADOW 110u
#define NET_TILE_AIM    111u
#define NET_PAL (5u | 0x08u)   // OBJ palette 5, tile bank 1

extern u8 miniboss_net_t;         // ticks since it last came nearer
extern u8 miniboss_warp_t, miniboss_warp_x, miniboss_warp_y;
extern u8 miniboss_lob_t, miniboss_lob_x, miniboss_lob_y;

BANKREF_EXTERN(miniboss_chase)
void miniboss_chase(entity_t *e) BANKED;
// Once a mini-boss's update, before its own. 1: it is warping, nothing else runs.
u8 miniboss_net_tick(entity_t *e) BANKED;
// Once a Colossus's update, for the skins BOSS_CAMPS names (#1996).
void boss_camp_tick(entity_t *e) BANKED;
// Harkstone's (harkstone.h brings the arena's reach_queue bytes, which this
// bank has no row for). Its stone is up when the boss room's statue is
// skin 0: HK_LIVE() less the test part body, which never runs a boss_tick.
#define HARK_SKIN_NET 0u
extern u8 hk_window;             // ticks Harkstone's core stays open
#endif

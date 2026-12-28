#ifndef QUINTRA_GAME_MINIBOSS_NET_H
#define QUINTRA_GAME_MINIBOSS_NET_H
// Mini-bosses that cannot be cheesed (#1928).
//
//   the walk   round whatever stands between it and the hero.
//   the warp   a mini-boss that has got nowhere for NET_STUCK ticks and is being
//              hurt blinks, marks a spot beside or behind the hero for NET_WARN
//              ticks, and goes there. Not again for NET_REST.
//   the lob    a hero who keeps within CAMP_BOX of one spot for CAMP_T, out of
//              its reach, is answered over any wall: a ring on the spot for
//              LOB_WARN ticks, the last LOB_FLY with the ball in the air.
//
// A hero fighting close (NET_CLOSE) is none of this module's business.
#include <gb/gb.h>
#include "core/types.h"
#include "game/entity.h"

#define NET_STUCK 150u     // ticks without getting anywhere
#define NET_BOX   10u      // px that count as getting somewhere
#define NET_HURT  90u      // ticks since its health last fell
#define NET_CLOSE 36u      // px on both axes: a close fight
#define NET_CLEAR 28u      // it never lands nearer the hero than this
#define NET_WARN  36u      // 21 to see it, and a step
#define NET_GRACE 40u      // ticks after landing before it attacks
#define NET_FIRST 45u      // fours of a tick into the fight
#define NET_REST  180u     // fours: 12 seconds from one to the next
#define NET_RETRY 15u      // fours, when the hero stood on the mark

#define CAMP_BOX  14u      // px either way
#define CAMP_T    120u     // twos of a tick: four seconds
#define LOB_WARN  48u
#define LOB_FLY   28
#define LOB_R     7u       // half its 14 px strike
#define LOB_AGAIN 70u      // of CAMP_T is behind you when the last one lands

// OBJ tiles 108..111, bank 1: no mini-boss room has anything there (the Wardens'
// art ends at 103, the stone guardians have 104..107, Rex's room loads its own).
#define NET_TILE_MARK   108u
#define NET_TILE_BALL   109u
#define NET_TILE_SHADOW 110u
#define NET_TILE_AIM    111u
#define NET_PAL (5u | 0x08u)   // OBJ palette 5, tile bank 1

extern u8 miniboss_warp_t, miniboss_warp_x, miniboss_warp_y;
extern u8 miniboss_lob_t, miniboss_lob_x, miniboss_lob_y;

BANKREF_EXTERN(miniboss_chase)
void miniboss_chase(entity_t *e) BANKED;
// Once a mini-boss's update, before its own. 1: it is warping, nothing else runs.
u8 miniboss_net_tick(entity_t *e) BANKED;
#endif

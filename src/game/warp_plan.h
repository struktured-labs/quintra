#ifndef QUINTRA_WARP_PLAN_H
#define QUINTRA_WARP_PLAN_H
// Warp Zones (#1926): where this dungeon's rifts are, what its witnesses say,
// and where each rift leads. Spec:
// docs/superpowers/specs/2026-12-28-warp-zones.md
//
// A pure function of the run seed, mirrored by warp.rs in quintra-procgen;
// change both together (scripts/test_warp_parity.py holds them to it). A rift
// ahead is the only room of its dungeon that fits its three hints, and the way
// back fails exactly one. A dungeon that cannot do that has no rift.
#include <gb/gb.h>
#include "core/types.h"
#include "game/run_state.h"   // warp_zone_t

// warp_zone.facts, as warp.rs packs a room's facts.
#define WARP_F_DOORS   0x0003u  // 1 to 3; 0: four
#define WARP_F_MIDDLE  0x0004u  // the map's third row; the two above: neither
#define WARP_F_LOW     0x0008u  // the rows under it
#define WARP_F_EAST    0x0010u  // the right half
#define WARP_F_WARDEN  0x0020u  // a Warden's room is next to it
#define WARP_F_WITNESS 0x0040u  // a witness's room is
#define WARP_F_EDGE    0x0080u  // the first or last column
#define WARP_F_FAR     0x0100u  // eight rooms or more from the entrance
#define WARP_F_NORTH   0x0200u  // it has a door north
#define WARP_F_SOUTH   0x0400u

// The kinds of hint, as warp.rs numbers them.
enum {
    WARP_DOORS = 0, WARP_HEIGHT, WARP_SIDE, WARP_WARDEN, WARP_WITNESS,
    WARP_EDGE, WARP_FAR, WARP_NORTH, WARP_SOUTH, WARP_KINDS
};

extern warp_zone_t warp_zone;    // this dungeon's
extern u8 warp_zones_on;         // 1; the tests' shim clears it (QUINTRA_RIFTS)

// Fills warp_zone for the dungeon the hero is in. Cheap once it is known; the
// first time it may solve another dungeon's map, so call it behind the veil.
void warp_plan_ensure(void) BANKED;
// At the prompt of a gate into the next dungeon, while the player reads it:
// its plan, and its Law Lock (riftwild_gate_prepare_law_lock's work, #1147).
// 1: a button was tapped meanwhile, which no poll will see.
u8 warp_plan_gate(void) BANKED;
// After a suspend was loaded, of any age.
void warp_plan_loaded(void) BANKED;
#define WARP_RUMOR_WITH    1    // with the clock leads ahead
#define WARP_RUMOR_AGAINST 2
u8 warp_plan_rumor(void) BANKED;

#endif

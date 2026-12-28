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

// The kinds of hint, as warp.rs numbers them.
enum {
    WARP_DOORS = 0, WARP_HEIGHT, WARP_SIDE, WARP_WARDEN, WARP_WITNESS,
    WARP_EDGE, WARP_FAR, WARP_NORTH, WARP_SOUTH, WARP_KINDS
};

#define WARP_NONE 0xFF

typedef struct {
    u8 ahead;               // local cell of the rift ahead, WARP_NONE: no rift
    u8 back;                // and of the way back
    u8 hint[3];             // WARP_* kinds, for the witnesses in cell order
    u8 target;              // the dungeon the rift ahead leads to, 0-based
    u8 back_target;
    u8 clockwise_ahead;     // 1: what turns with the clock leads ahead
} warp_zone_t;

extern warp_zone_t warp_zone;    // this dungeon's
extern u8 warp_zones_on;         // 0 until the feature ships (tests set it)

// Fills warp_zone for the dungeon the hero is in. Cheap once it is known; the
// first time it may solve another dungeon's map, so call it behind the veil.
void warp_plan_ensure(void) BANKED;
// At the prompt of a gate into the next dungeon, while the player reads it:
// its plan, and its Law Lock (riftwild_gate_prepare_law_lock's work, #1147).
void warp_plan_gate(void) BANKED;

#endif

#ifndef QUINTRA_WYRM_LIMBS_H
#define QUINTRA_WYRM_LIMBS_H
// Rimeweaver's frost limbs (#1904), Acts I and II. What they do is what comes
// next: both spread is an ice curtain, one driven down is that side freezing.
// Spec: docs/superpowers/specs/2026-12-27-rimeweaver-limbs-phase-two.md
//
// Background tiles beside his body, so they cost no sprite and hide no
// bullet; a picture only, no wall and no hit. The pose follows his mode.
#include "core/types.h"

#define LIMB_NONE   0            // folded in: no room, a lunge, or torn off
#define LIMB_REST   1
#define LIMB_SPREAD 2
#define LIMB_SLAM   3

// Idle ticks both limbs stand spread before the first curtain (21 is an average
// player's reaction).
#define WY_SPREAD_TICKS 28
// The slam: the raise, then the floor's warning, then deep ice.
#define WY_SLAM_RAISE   8
#define WY_SLAM_WARN    48
#define WY_SLAM_ICE     90
#define WY_SLAM_W       6        // tiles, on rows WY_SLAM_TY.. to the south wall
#define WY_SLAM_H       6
#define WY_SLAM_TY      9

extern u8 wy_limb[2];            // the pose on screen, left and right
extern u8 wy_slam;               // the side the next slam takes: 0 left, 1 right

// The tiles up and the drawn limbs again: a new fight or a room redraw.
void wyrm_limbs_stamp(void) BANKED;
// Once a tick after the fight's: at most one limb redrawn.
void wyrm_limbs_tick(void) BANKED;
// Both off the floor at once (the kill).
void wyrm_limbs_clear(void) BANKED;
// Is tick t of an idle in Acts I and II, and how far its curtains wait for the tell.
u8 wyrm_spread_ticks(void) BANKED;
// The slam's tick t; 1 when it is over.
u8 wyrm_slam_tick(u8 t) BANKED;

#endif

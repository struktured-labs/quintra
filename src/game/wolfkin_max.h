#ifndef QUINTRA_GAME_WOLFKIN_MAX_H
#define QUINTRA_GAME_WOLFKIN_MAX_H

#include <gb/gb.h>
#include "core/types.h"

// Wolfkin's full-Will MAX splits by input (FFA style, issue #438).
// Spec: docs/superpowers/specs/2026-12-03-wolfkin-max-dive-spin.md
//
//  d-pad + A  Sword Dive: the hero and a parented stab blade dash out along
//             the aim, then come back to the exact origin pixel. Full
//             i-frames for the round trip only. The Moonfang lane fan and the
//             Will wave fire once at the cast; Cross-Rend shears at the turn.
//  A alone    Whirlwind: a looping 360 blade that keeps going while A is
//             held, up to WOLFKIN_SPIN_MAX_TICKS. He can walk at ~75% speed.
//             No i-frames. The shared recast lock is armed when the spin ends.
// Mastery (#1682) scales both, latched at the cast: the reach, blade damage
// and spin cap below are L4's (will_levels.c). L1 dives behind a frontal guard
// instead of i-frames.
#define WOLFKIN_MAX_IDLE   0
#define WOLFKIN_MAX_OUT    1
#define WOLFKIN_MAX_BACK   2
#define WOLFKIN_MAX_SPIN   3

#define WOLFKIN_DIVE_REACH      104   // cardinal px before the turn
#define WOLFKIN_DIVE_REACH_DIAG  72   // per axis (~102 px Euclidean)
#define WOLFKIN_DIVE_STEP         4   // px per logic tick, cardinal
#define WOLFKIN_DIVE_STEP_DIAG    3   // px per axis per tick (~4.2 px)
#define WOLFKIN_DIVE_GUARD_FRAMES 20  // L1 guard: 16 ticks of flight + slack
#define WOLFKIN_MAX_RECOVERY     24   // fire_cooldown after landing / spin end
#define WOLFKIN_SPIN_MAX_TICKS  480   // 8 s; bump toward 600 for a 10 s cap
#define WOLFKIN_SPIN_DMG_MIN      5
#define WOLFKIN_SPIN_DMG_MAX      7

extern u8 wolfkin_max_mode;
// The leg the dive blade is cutting along: knockback direction for its hits.
extern i8 wolfkin_max_leg_dx, wolfkin_max_leg_dy;
extern i16 wolfkin_max_origin_x, wolfkin_max_origin_y;
extern u16 wolfkin_max_spin_ticks;

// Nonzero when the pad is neutral (the cast becomes the whirlwind).
u8 wolfkin_max_pad_neutral(void) BANKED;
// Start the whirlwind. Returns 0 (Will not spent) when there is no room for
// the blade in the entity table.
u8 wolfkin_max_begin_spin(u8 damage) BANKED;
// Start the dive along dir8. damage is the MAX damage (tier included).
void wolfkin_max_begin_dive(u8 dir, u8 damage) BANKED;
// From room.c's movement block on each logic tick while a MAX is live (it is
// not called while idle). Returns nonzero
// while the dive owns the hero's position (ordinary movement is skipped).
u8 wolfkin_max_tick(u8 keys) BANKED;
// End a live dive or whirlwind now, as if it had landed (solmar_swap.c).
void wolfkin_max_cancel(void) BANKED;

#endif

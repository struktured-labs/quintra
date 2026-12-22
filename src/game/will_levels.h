#ifndef QUINTRA_GAME_WILL_LEVELS_H
#define QUINTRA_GAME_WILL_LEVELS_H

#include <gb/gb.h>
#include "core/types.h"

// Max-Will mastery: the art level a starter MAX fires (1..4) and the
// intra-tier XP toward the next. Spec:
// docs/superpowers/specs/2026-11-21-max-will-levels.md (§3.3-§3.8, §4).
// player.will_level stays the banked Will pips (Waygear tiers); this cap is
// separate and never gates a fire.
//
// Wolfkin, Corvin and Picsean fire a levelled art on its own clocks. The
// other champions keep the shipped full art and the L4 charge and recast
// clocks (will_levels_clock).

#define MAXWILL_MIN 1
#define MAXWILL_MAX 4

u8  will_levels_art(void) BANKED;     // 1..4, the art the cap fires
u8  will_levels_clock(void) BANKED;   // 1..4, index of the charge/lock clock
u16 will_levels_recast_frames(void) BANKED;   // 180 / 240 / 300 / 360
// will_charge_tick's drain: spend the fraction at the level's threshold,
// possibly more than once a frame (16 + SPD can exceed a low spend).
// Returns 1 when the first pip is full.
u8  will_levels_drain(void) BANKED;

void will_levels_on_load(void) BANKED;    // Continue: clamp cap, clear L4 XP
// j is the defeated enemy's slot; the kind (§3.3) is read from it.
void will_levels_on_kill(u8 j) BANKED;
void will_levels_on_max_cast(void) BANKED;  // +2 on a committed cap-level MAX

// Wolfkin (§4, #1682), read once at the cast. Dive blade damage at the cap's
// 30 / 53 / 77 / 100% (L4 is unscaled), and the px of the full reach the cap
// leaves out, so a dive is 16 / 24 / 34 / 52 ticks out and home.
u8  will_levels_dive_damage(u8 dmg) BANKED;
u8  will_levels_dive_cut(u8 diag) BANKED;
// Whirlwind hold cap: 120 / 240 / 360 / 480 ticks.
u16 will_levels_spin_ticks(void) BANKED;

// Tide Vortex shape for the cap (§4), latched by will_levels_vortex at
// each cast: lifetime, growth ticks, /256 damage factor (0 = the full L4
// art, which also keeps the shot wash), and the ease-table step
// 72 * 256 / grow that stretches the 72-tick ease over a shorter growth.
extern u8 vortex_life, vortex_grow, vortex_mul;
extern u16 vortex_ease_step;
// Latch the shape; returns the level's radius cap for the caller's rmax.
u8 will_levels_vortex(void) BANKED;
// One vortex hit's damage: the level factor, then the heavy-body cap.
u8 will_levels_vortex_damage(u8 dmg, u8 heavy) BANKED;
// Keep the level's cels of the 12-cel layout, packed at the head so a
// clipped draw (Serpent / Cinder fights start at OAM 32) still shows them.
void will_levels_vortex_trim(u8 *seg) BANKED;

#endif

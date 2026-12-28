#ifndef QUINTRA_GAME_WILL_MAXFX_H
#define QUINTRA_GAME_WILL_MAXFX_H

#include <gb/gb.h>
#include "core/types.h"

// Max-Will v2: authored full-Will arts for Sauran, Vespine, Corvin and the
// second beat of Wolfkin's Moonfang. Picsean's Tide Vortex is the bar and
// keeps its own controller (picsean_vortex.c).
// Spec: docs/superpowers/specs/2026-11-17-max-will-v2.md
//
// One controller runs at a time (one champion per run). It rides the Tide
// Vortex's dispatch: begin sets picsean_vortex_ticks, so combat's vortex tick,
// room_draw_overlays and entity_init_room's abort reach it with no new hooks
// in the hot combat loop. Damage goes through
// one inert PROJ_AUX_VORTEX carrier and combat_apply_player_shot_hit, so
// weakness, LCK, status, Colossus caps and kill rewards match every other
// weapon. Each body is hit at most once per beat (per-cast hit masks).
// Visuals: CGB palette washes (0 OAM), OBJ tiles 200..203 reloaded per cast,
// FX cels (put 0..3) always land in OAM 32..35, the legacy 4-slot tail.
// Aftershock's T-fault wall reuses those same four slots after the pylons
// hide (t>=48). Hits stay on the carrier / AABB, so dropped cosmetics
// never take a hit with them.
#define WILL_MAXFX_OAM_LO 32
#define WILL_MAXFX_OAM_N  4
/* The art's OBJ cells as will_maxfx_draw copies them to WILL_MAXFX_OAM_LO
   (#1357: oam_cap tells whether the art was drawn last). */
extern u8 will_maxfx_oam[WILL_MAXFX_OAM_N * 4];
/* The first OAM cell the last draw lit: 32, or in 24..31 while Corvin's L4
   corona shows (will_corvin.h). The line cap counts from here. */
extern u8 will_maxfx_oam_lo;
#define WILL_MAXFX_TILE   200

// Lifetimes in combat ticks.
#define WILL_MAXFX_SAURAN_TICKS  64
#define WILL_MAXFX_VESPINE_TICKS 54   // L3 and L4; L1 18, L2 28
#define WILL_MAXFX_CORVIN_TICKS  48
// Wolfkin's L1 and L2 (no shear) end with the dive's flight. L3 ends 8 ticks
// after the turnaround shear; L4's scars linger to f42 at least. 120 is only
// a safety cap.
#define WILL_MAXFX_WOLFKIN_L1    16
#define WILL_MAXFX_WOLFKIN_L2    24
#define WILL_MAXFX_WOLFKIN_L4    42
#define WILL_MAXFX_WOLFKIN_TICKS 120

// Every starter MAX shares the Tide Vortex's recast lock, 360 frames at L4
// and shorter below it for the heroes whose art is levelled
// (picsean_vortex_slow_charge / picsean_vortex_ready_at).
#define WILL_MAXFX_HEAVY_CAP 6

// Nonzero while an art runs: 1 + class id.
extern u8 will_maxfx_live;
// Ticks elapsed since the cast (test telemetry).
extern u8 will_maxfx_t;

// Nonzero when the shared MAX recast lock still holds.
u8 will_maxfx_locked(void) BANKED;
// Arm the shared lock for the current level (Picsean's begin arms it itself).
void will_maxfx_arm_lock(void) BANKED;
// Start the class's art. dir is the dir8 index, damage the MAX damage
// (tier already added). Returns nonzero if it committed (carrier allocated).
u8 will_maxfx_begin(u8 class_id, u8 dir, u8 damage) BANKED;
// Sword Dive turnaround: Cross-Rend shears at (x, y) world px (#438).
void will_maxfx_wolfkin_turn(i16 x, i16 y) BANKED;
// Called from picsean_vortex_tick/draw while will_maxfx_live is set.
void will_maxfx_tick(void) BANKED;
void will_maxfx_draw(void) BANKED;
// Picsean's crest: surf crash then a three-note bubbling run (step 0..6).
void will_maxfx_surf(u8 step) BANKED;

// A wash's colours on floor and wall (picsean_vortex.c has the room). An art
// takes its own off on a tick; ticks stop for a hit-stop, a death or a reward's
// ceremony, so after this many real frames the draw takes it off (#1902).
#define WILL_FLASH_FRAMES 24         // the two near-white ones
#define WILL_WASH_FRAMES  90
void will_wash_note(void) BANKED;    // before the wash is loaded
void will_wash_on(u8 frames) BANKED; // after
void will_unwash(void) BANKED;       // the room's own light back, if washed

#endif

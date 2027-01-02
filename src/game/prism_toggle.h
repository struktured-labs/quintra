#ifndef QUINTRA_GAME_PRISM_TOGGLE_H
#define QUINTRA_GAME_PRISM_TOGGLE_H

#include <gb/gb.h>
#include "core/types.h"

// Prism Toggle: a switch-and-gate chamber laid over the wide 31x31 court.
// Two or three switches (the prism orbs), each with its own set of gates to
// flip; the sets overlap, so a later switch can shut the way an earlier one
// opened (#1728). Templates, wiring and the search that proves every
// chamber live in prism_layout.c and its Rust mirror,
// tools/crates/quintra-procgen/src/prism_toggle.rs.
#define PRISM_X0 3
#define PRISM_Y0 4
#define PRISM_W 12
#define PRISM_H 11
#define PRISM_GATES 5
#define PRISM_SWITCHES 3

// Seconds a strike lasts before the chamber sets itself back: Stage 1, then
// Stages 2-3, then 4-9; Easy gets PRISM_SECONDS_EASY more. The Rust mirror
// (walks_fit_the_strike_clock) asks each clock for twice the longest leg of
// the solution, three times on Stage 1: a leg is the walk at the slowest
// hero's base speed plus the strike and the gates' pulse. The margin is for
// finding the way and the ring guards, not for a sprint (#2071).
#define PRISM_SECONDS_STAGE1 24
#define PRISM_SECONDS_EARLY 20
#define PRISM_SECONDS_LATE 22
#define PRISM_SECONDS_EASY 6

// One class per 2x2 cell, written by prism_prepare: palette in bits 5-7,
// gate or switch number in bits 2-4, kind in bits 0-1; 0 is ordinary
// terrain. Render paths read it inline (no far call per tile).
#define PRISM_CLASS_NONE 0
#define PRISM_KIND_GATE  1
#define PRISM_KIND_ORB   2
#define PRISM_KIND_GOAL  3
#define PRISM_KIND(c)    ((c) & 3)
#define PRISM_INDEX(c)   ((u8)((c) >> 2) & 7)
#define PRISM_CLASS_OF(kind, index, pal) ((u8)((pal) << 5 | (index) << 2 | (kind)))
#define PRISM_CLASS_GOAL PRISM_CLASS_OF(PRISM_KIND_GOAL, 0, BGPAL_DOOR)
extern u8 prism_class[PRISM_H][PRISM_W];
// Gates raised now, one bit per gate (bit 0: gate a).
extern u8 prism_raised;
// The gates each switch flips (bits as prism_raised), 0 for no such switch.
extern u8 prism_flips[PRISM_SWITCHES];
// This chamber is laid out right to left.
extern u8 prism_mirror;

// Palette for one chamber tile, or 0xFF when the tile is ordinary terrain.
// Every switch has a colour. A gate's two posts carry the colours of the
// switches that move it (both alike when one switch does), raised or
// lowered, so the wiring can be read before anything is struck.
#define PRISM_IN(x, y) ((u8)((u8)(x) - PRISM_X0) < 2 * PRISM_W \
    && (u8)((u8)(y) - PRISM_Y0) < 2 * PRISM_H)
#define PRISM_CLASS(x, y) (PRISM_IN(x, y) \
    ? prism_class[(u8)((u8)(y) - PRISM_Y0) >> 1][(u8)((u8)(x) - PRISM_X0) >> 1] \
    : PRISM_CLASS_NONE)
// Switches and the seal (kinds 2 and 3) draw from VRAM bank 1, where
// prism_art_load put their own art.
#define PRISM_ATTR_OF(c) ((c) ? (u8)((u8)((c) >> 5) | (u8)(((c) & 2) << 2)) : 0xFF)
#define PRISM_ATTR_AT(x, y) PRISM_ATTR_OF(PRISM_CLASS(x, y))
#define PRISM_IS_ORB(x, y) (PRISM_KIND(PRISM_CLASS(x, y)) == PRISM_KIND_ORB)

void prism_prepare(u32 seed, u8 bosses_beaten, u8 solved) BANKED;
// The room seed's chamber (prism_layout.c): fills prism_class with template
// letters, prism_raised, prism_flips, prism_mirror, and gate_sw with the
// switches (bitmask) of each gate.
void prism_layout_load(u32 seed, u8 bosses_beaten, u8 *gate_sw) BANKED;
// A player strike landed on (tx, ty). Returns 1 when it hit a prism orb.
u8 prism_strike(u8 tx, u8 ty) BANKED;
// A player shot stopped on tile t at (tx, ty): Sun Lattice vane (pillar) or
// Prism Toggle orb (crystal). Keeps both dispatches out of bank 3.
void prism_shot_tile(u8 t, u8 tx, u8 ty) BANKED;
// Per-frame: strike cooldown, the pulse over the gates a strike flipped,
// strike clock, goal check. Returns 1 on the frame the goal is reached.
u8 prism_tick(void) BANKED;
// After entity updates in a still-locked chamber: snap the center inmate
// back if it walked out of the goal pocket through a lowered gate.
void prism_pen_inmate(void) BANKED;
void prism_place_flavor_guards(void) BANKED;
// 0xFF when this visit has no contained center inmate.
extern u8 prism_inmate_idx;
extern u8 prism_inmate_tx, prism_inmate_ty;

// Spawn burrows (prism_spawner.c), solid while the chamber is locked: one
// tile in each room at the spine crossing (top left, top right, bottom
// right, bottom left, before the mirror), then two corners of the ring.
#define PRISM_BURROWS 6
#define PRISM_BURROW_X { 12, 15, 15, 12, 29, 1 }
#define PRISM_BURROW_Y { 13, 13, 16, 16, 1, 29 }
// puzzle_spawner_state in a prism chamber: these bits, plus one per burrow.
#define PRISM_SPAWNER_TAG 0xC0
void prism_spawner_prepare(void) BANKED;
// The switch and seal tiles, on room entry and after the Pack.
void prism_art_load(void) BANKED;
void prism_spawner_tick(void) BANKED;

#endif

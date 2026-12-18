#ifndef QUINTRA_GAME_SUN_LATTICE_H
#define QUINTRA_GAME_SUN_LATTICE_H

// Sun Lattice light-reflection puzzle (Stage 3+ Trial / Waystone rooms).
// See docs/superpowers/specs/2026-11-15-sun-lattice-light-puzzles.md.
//
// The generator and tracer in sun_lattice_gen.c are plain C with no GBDK
// dependency so scripts/test_sun_lattice_parity.py can compile them on the
// host and compare them with the Rust reference in quintra-procgen.

#include "core/types.h"

#ifdef SL_HOST
#define SL_BANKED
#else
#include <gb/gb.h>
#define SL_BANKED BANKED
#endif

#define SL_MAX_FIX   20
#define SL_MAP_W     20
#define SL_MAP_H     17
#define SL_BITS      43   // ceil(20 * 17 / 8)
#define SL_DWELL     12   // frames every Obelisk must stay lit
#define SL_DEBOUNCE  8    // frames before the same vane may turn again

// Fixture kinds. Every fixture occupies one 8x8 cell and is BGT_PILLAR in
// room_tilemap, so collision, enemies and hostile shots treat it like any
// other solid post; only the lattice layer knows what it really is.
enum {
    SLK_EMITTER = 1,   // Sun Brazier, fires sl_dir[i]
    SLK_VANE,          // rotatable Helio Vane
    SLK_FIXED,         // Fixed Vane: reflects, never rotates
    SLK_BIFROST,       // Bifrost Wedge T-splitter
    SLK_OBELISK,       // Solar Obelisk target
};

// sl_ang: 0 = '/', 1 = '\', 2 = '-', 3 = '|' (flat panes, rotatable vanes
// only). Directions: 0 N, 1 E, 2 S, 3 W.
extern u8 sl_n;
extern u8 sl_x[SL_MAX_FIX];
extern u8 sl_y[SL_MAX_FIX];
extern u8 sl_kind[SL_MAX_FIX];
extern u8 sl_ang[SL_MAX_FIX];     // vane angle, or emitter direction
extern u8 sl_solved_ang[SL_MAX_FIX];
extern u8 sl_lit[SL_MAX_FIX];     // obelisk lit this trace
extern u8 sl_crystal_x, sl_crystal_y; // 0xFF when the room has no blocker
extern u8 sl_beam_h[SL_BITS];
extern u8 sl_beam_v[SL_BITS];
#ifdef SL_HOST
extern u8 sl_fixbits[SL_BITS];
#else
// #1499: three Sun Lattice bitmaps live inside the Prism Toggle's class map.
// A room is one puzzle kind or the other (room_puzzle_kind), every reader
// of either side is behind that kind, and each side's prepare rewrites its
// bytes on room entry before anything reads them, so the two never hold
// live data at once. prism_class is the real symbol (scripts read it by
// name); sl_beam_h/v stay real for the same reason.
// scripts/check_puzzle_overlay.py gates this at link time.
#include "game/prism_toggle.h"
#define SL_OVERLAY_FIXBITS 0
#define SL_OVERLAY_OCC     SL_BITS
#define SL_OVERLAY_OLD_H   (2 * SL_BITS)
#define SL_OVERLAY_END     (3 * SL_BITS)
#define sl_overlay(off)    (&prism_class[0][0] + (off))
#define sl_fixbits         sl_overlay(SL_OVERLAY_FIXBITS)
// The overlay must fit the class map.
typedef char sl_overlay_fits[(SL_OVERLAY_END <= PRISM_H * PRISM_W) ? 1 : -1];
#endif
#define SL_TOUCH_BYTES 3          // ceil(SL_MAX_FIX / 8)
extern u8 sl_touch[SL_TOUCH_BYTES]; // bit i: the last trace reached vane i
#define SL_TOUCHED(b, i) ((b)[(u8)((i) >> 3)] & (u8)(1u << (u8)((i) & 7)))
extern u8 sl_attempts;            // generator attempts used (0xFF = fallback)
// One strike turns a vane 45 degrees: '|' -> '/' -> '-' -> '\' -> '|'.
// A macro, not a table: sun_lattice.c and sun_lattice_gen.c sit in
// different banks, so neither may read the other's const data.
#define SL_NEXT_ANG(a) ((u8)((a) < 2 ? (a) + 2 : 3 - (a)))

// Build the solved optical tree for this seed and stage, then scramble it.
// role: 0 Trial, 1 Waystone; bosses_beaten: run_state.bosses_beaten.
void sl_generate(u32 seed, u8 bosses_beaten, u8 role) SL_BANKED;
// Trace every beam into sl_beam_h / sl_beam_v and sl_lit. When use_map is
// nonzero, room_tilemap terrain can stop a beam (walls, pillars, crystals).
// Returns 1 when every Obelisk is lit.
u8 sl_trace(u8 use_map) SL_BANKED;

#ifndef SL_HOST
// Runtime layer (sun_lattice.c).
void sun_lattice_prepare(u32 seed, u8 role, u8 solved) BANKED;
void sun_lattice_paint_all(void) BANKED;
// A player strike landed on solid cell (tx, ty). Returns 1 when that cell
// is a lattice fixture (the shot is consumed), rotating a vane if allowed.
u8 sun_lattice_strike(u8 tx, u8 ty) BANKED;
// Hookshot tip reached (tx, ty). Returns 1 when it snagged and spun a
// rotatable vane; the hook then retracts instead of pulling the champion.
u8 sun_lattice_hook(u8 tx, u8 ty) BANKED;
// Terrain changed (crystal shattered): retrace and repaint.
void sun_lattice_retrace(void) BANKED;
// Per-frame: debounce and the lit dwell. Returns 1 on the solve frame.
u8 sun_lattice_tick(void) BANKED;
// Animation (sun_lattice_art.c): beam shimmer, mirror highlight and the
// reflection sparkle. Display only; call once per frame in a lattice room.
void sun_lattice_animate(void) BANKED;
#endif

#endif

#ifndef QUINTRA_RENDER_HEXA_BG_H
#define QUINTRA_RENDER_HEXA_BG_H

#include <gb/gb.h>
#include "core/types.h"

// Hexa Dragmar's 31x31 sanctum background (#1300 step 4). See hexa_bg.c.

#define HEXA_BG_LIMBS 6        // the five class limbs, then the tail (5)
#define HEXA_POSE_IDLE 0
#define HEXA_POSE_TELEGRAPH 1  // the one drawn pose: from the wind-up to the
#define HEXA_POSE_ATTACK 1     // end of the strike the mouth stays open (#1765)
#define HEXA_COIL_MAX 4        // segments lit in one wave

/* Where hexa_bg's state lives in reach_queue (hexa_bg.c), and the two bytes
   the fight reads without a far call: a limb's pose on screen, and the limb
   being rewritten (0xFF none). Needs game/spawn_reach.h's reach_queue. */
#define HEXA_BG_SCRATCH_OFS 646
#define HEXA_BG_POSE_HAVE(l) (((u8 *)reach_queue)[HEXA_BG_SCRATCH_OFS + (l)])
#define HEXA_BG_POSE_LIMB (((u8 *)reach_queue)[HEXA_BG_SCRATCH_OFS + 2 * HEXA_BG_LIMBS + 1])
#define HEXA_COIL_OFF 0
#define HEXA_COIL_WARN 1
#define HEXA_COIL_HOT 2
#define HEXA_COIL_CALM 3       // the Doom's safe ground (#1586)

/* Collision proxies (every cell floor) and a fresh pose/coil state. Call
   before room_draw_tilemap. */
void hexa_bg_prepare(void) BANKED;
/* The whole 31x31 map and its attributes, idle art (hexa_bg_stamp). */
void hexa_bg_paint(void) BANKED;
/* After room_draw_tilemap, on entry and every resume: the whole map, tile
   data (both VRAM banks) and palettes; the live poses and coil wave are laid
   down again over the next frames. */
void hexa_bg_stamp(u8 spotlight, u8 phase) BANKED;
/* The heart's colours for a phase; blink dims them. Shut, it is stone that
   takes back more of its colour each phase; open (hexa_heart_open) it has
   all of it (#1765). lit 1: its full colours for a moment; 2: the beat. */
void hexa_bg_heart_lit(u8 lit) BANKED;
void hexa_bg_set_phase(u8 phase, u8 spotlight) BANKED;
void hexa_bg_core_blink(u8 dim) BANKED;
/* Ask for a limb's pose; the tick swaps it in within its cell budget. */
void hexa_bg_pose(u8 limb, u8 pose) BANKED;
/* The pose on screen, 0xFF while it is being rewritten. */
u8 hexa_bg_pose_shown(u8 limb) BANKED;
/* Coil hazards: segs is HEXA_COIL_MAX segment ids (0 unused). start warns
   (a flash), hot lights them, end puts them back. */
void hexa_bg_coil_start(const u8 *segs) BANKED;
// #1300 step 5: a floor mark (cells x0..x1, y0..y1, columns gap0..gap1
// left clear) warns like a coil wave; hexa_bg_coil_hot/_end drive it too.
void hexa_bg_mark_start(u8 x0, u8 y0, u8 x1, u8 y1, u8 gap0, u8 gap1) BANKED;
/* The Six-fold Breath's safe ground (#1586): the floor and coil cells of the
   box take palette 4, which the Doom has turned calm; heads and heart keep
   their own colours. A wider box may follow; hexa_bg_coil_end clears it. */
void hexa_bg_calm(u8 x0, u8 y0, u8 x1, u8 y1) BANKED;
u8 hexa_bg_mark_hits(u8 tx, u8 ty) BANKED;
void hexa_bg_coil_hot(void) BANKED;
void hexa_bg_coil_end(void) BANKED;
/* The wave's state once fully drawn, 0xFF while it is being painted. */
u8 hexa_bg_coil_state(void) BANKED;
/* 1 when world cell (tx, ty) is part of a hot, fully drawn wave. */
u8 hexa_bg_coil_hits(u8 tx, u8 ty) BANKED;
/* Once a frame while the sanctum is up: the warning flash, then pose and
   coil cells within the frame's cell budget. */
void hexa_bg_tick(void) BANKED;

#endif

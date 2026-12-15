#ifndef QUINTRA_GAME_BOSS_ARENA_H
#define QUINTRA_GAME_BOSS_ARENA_H

// #1301: scrolling multi-screen boss arenas, the reusable engine.
//
// A boss arena is a wide boss room (up to the 248x248 world, 31x31 tiles,
// which fits the hardware BG map: scrolling never streams) whose camera is
// driven by a per-phase ROM table instead of the plain hero follow:
//   bounds   the camera's own min/max per axis (inside the world's)
//   lock     an axis held at its minimum bound (a corridor, a fixed screen)
//   focus    the view is pulled toward a boss entity: centre = hero +
//            (focus - hero) >> shift, so both stay framed
//   step     the most pixels the camera moves in a frame
//
// Arenas are defined in boss_arena.c (one table per arena id); a consumer
// (Hexa Dragmar first) calls boss_arena_begin on entry and
// boss_arena_set_phase / _set_focus as its fight changes.
//
// No WRAM: the state lives in the spawn-reach scratch, bytes 642..645
// (spawn_reach.h). Those overlap only the Riftwild set-piece fit maps, and a
// Riftwild room is never a boss room: every frame gate tests
// procgen_current_room_is_boss first, and every assignment of that flag
// clears ARENA_ON, so a stale byte can never switch an arena on.

#include <gb/gb.h>
#include "core/types.h"
#include "game/spawn_reach.h"
#include "game/entity.h"

#define SCRATCH_ARENA   ((u8 *)reach_queue + 642)
#define ARENA_ON        (SCRATCH_ARENA[0])   // nonzero: the arena camera rules
#define ARENA_ID        (SCRATCH_ARENA[1])
#define ARENA_PHASE     (SCRATCH_ARENA[2])
#define ARENA_FOCUS     (SCRATCH_ARENA[3])   // entity slot, 0xFF none

#define ARENA_NO_FOCUS  0xFF

// Step 2 (#1301): a world-space part body. Its bytes sit at 668..671, past
// the Riftwild fit maps (..667) and short of the flood's pointers (672..):
// nothing else in the scratch writes them, and every room build clears
// ARENA_BODY anyway.
#define ARENA_BODY      (SCRATCH_ARENA[26])  // body id + 1; 0 none
#define ARENA_PART_LIVE (SCRATCH_ARENA[27])  // bit n: part n is present
#define ARENA_HIT_PART  (SCRATCH_ARENA[28])  // the part the last hit struck
#define ARENA_BODY_SLOT (SCRATCH_ARENA[29])  // the anchor's entity slot

// Step 3 (#1301): off-screen threat cues, at most ARENA_CUES at a time.
// Each cue is a world point (u8 x, u8 y: worlds are at most 248 px) and a
// frame count, 3 bytes at reach_queue 608..613, shared with the Kite
// Kennel's room state (spawn_reach.h): the Kennel is a puzzle pocket, never
// a boss room, ticks only inside its pocket and rebuilds those bytes on
// entry; the flood never queues past 607. Cleared on every room build.
#define ARENA_CUES      2
#define ARENA_CUE(n)    ((u8 *)reach_queue + 608 + (n) * 3)   // [0] x, [1] y, [2] frames
#define CUE_RUMBLE      0x01   // boss_arena_cue flag: a short room_shake too

// Body ids (the tables in boss_arena.c).
#define ARENA_BODY_TEST 0   // a core, a far arm and a tail; tests only
#define ARENA_BODY_FREE 1   // the consumer owns its parts (Hexa Dragmar)
#define ARENA_BODY_COUNT 2

// Part flags.
#define PART_HURT  0x01   // player shots strike it (damage goes to the anchor)
#define PART_TOUCH 0x02   // touching it hurts the hero

// Arena ids (the tables in boss_arena.c).
#define ARENA_GENERIC   0   // hero follow, full bounds; test and fallback
#define ARENA_HEXA      1   // Hexa Dragmar's sanctum, phases = hexa_phase
#define ARENA_COUNT     2

// Phase lock flags.
#define ARENA_LOCK_X    0x01
#define ARENA_LOCK_Y    0x02

void boss_arena_begin(u8 arena_id) BANKED;
void boss_arena_set_phase(u8 phase) BANKED;
void boss_arena_set_focus(u8 slot) BANKED;
void boss_arena_end(void) BANKED;
// Once a frame from room_draw while ARENA_ON in a boss room: moves
// room_camera_x/y by the current phase's rules.
void boss_arena_camera_tick(void) BANKED;

// A part body: a giant Colossus anchor whose body is a ROM table of parts,
// each a grid of 8x8 cells at a world offset from the anchor. It rides the
// large-boss identity (large_boss_index), so every boss-only branch already
// in combat, contact, the line cap and the boss exemptions takes it, and an
// ordinary room pays nothing. The camera's visibility refreshes leave the
// anchor's EF_ON_SCREEN alone while the body is live (begin sets it), so a
// part out of view is still struck and still hurts, and the anchor's AI
// keeps running; a consumer may still clear it for an untargetable window. A hit's damage goes to the anchor;
// ARENA_HIT_PART names the part for the consumer.
// Requires a giant anchor (ENEMY_STONE_SENTINEL, ai_data[3] & 1); else no-op.
//
// ARENA_BODY_FREE (step 4) is a body whose parts its consumer owns: it is
// NOT bound to large_boss_index, so none of the table body's dispatch runs;
// the consumer keeps its own hit, touch and draw hooks (Hexa's predate the
// engine and are world-space), keeps its anchor's EF_ON_SCREEN set (the
// sector visibility pass keys on large_boss_index), and calls
// boss_arena_cue_draw from its draw. The engine gives it the camera, the
// cues, and an anchor the motion code's visibility refresh leaves alone.
void boss_arena_body_begin(u8 slot, u8 body_id) BANKED;
void boss_arena_body_end(void) BANKED;
// Draws the live parts from `oam` with the camera subtracted, cells out of
// view skipped; returns the next free cell. Called in place of
// large_boss_draw while ARENA_BODY is set.
u8 boss_arena_body_draw(u8 oam) BANKED;
// 1 when the shot overlaps a live PART_HURT part (ARENA_HIT_PART set).
u8 boss_arena_shot_part(const entity_t *shot) BANKED;
// 1 when the hero touches a live PART_TOUCH part.
u8 boss_arena_touches_player(void) BANKED;

// Warns of an attack from world (wx, wy) for up to `frames` frames: while
// that point is out of view a blinking arrow sits on the view's edge facing
// it, cleared once the point comes into view or the frames run out. Returns
// 1 when the point is out of view (the cue is shown), so a consumer can
// hold an attack that starts off-screen for ARENA_CUE_MIN_WARN frames.
// Cues are drawn by the part body (boss_arena_body_draw, or a free body's
// own draw through boss_arena_cue_draw); with no body live, or both cue
// slots busy, nothing is shown and 0 is returned.
#define ARENA_CUE_MIN_WARN 30
u8 boss_arena_cue(u8 wx, u8 wy, u8 frames, u8 flags) BANKED;
// Draws the live cues from `oam`, short of `limit`; returns the next cell.
u8 boss_arena_cue_draw(u8 oam, u8 limit) BANKED;
// The cue arrows: right at OBJ 255 in VRAM bank 1, down at OBJ 255 in bank
// 0. No room loads or draws either (the death screen, title, intro and
// vignettes, which can, never run in a boss room); room_load_dynamic_fx_identity
// uploads both on every boss-room entry and resume (Pack, arena-door
// CONTINUE), as it does the boss shot art.
#define ARENA_CUE_TILE  255
void boss_arena_cue_tiles_load(void) BANKED;

#endif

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

#define SCRATCH_ARENA   ((u8 *)reach_queue + 642)
#define ARENA_ON        (SCRATCH_ARENA[0])   // nonzero: the arena camera rules
#define ARENA_ID        (SCRATCH_ARENA[1])
#define ARENA_PHASE     (SCRATCH_ARENA[2])
#define ARENA_FOCUS     (SCRATCH_ARENA[3])   // entity slot, 0xFF none

#define ARENA_NO_FOCUS  0xFF

// Arena ids (the tables in boss_arena.c).
#define ARENA_GENERIC   0   // hero follow, full bounds; test and fallback
#define ARENA_COUNT     1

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

#endif

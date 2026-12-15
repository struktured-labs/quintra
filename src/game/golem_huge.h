#ifndef QUINTRA_GOLEM_HUGE_H
#define QUINTRA_GOLEM_HUGE_H
// Huge Golem (#1306): a background-tile torso with two sprite fists.
// Spec: docs/superpowers/specs/2026-12-15-huge-golem.md
#include <gb/gb.h>
#include "core/types.h"
#include "game/entity.h"
#include "game/spawn_reach.h"
#include "render/golem_huge_gen.h"
#include "render/large_boss.h"
#include "game/procgen.h"

#define GOLEM_SKIN 6

// Torso placement in the 28x17 arena (room_tilemap columns 0..19).
#define GH_X0   ((28 - GH_W) / 2)
#define GH_Y0   1
#define GH_PX_X ((i16)GH_X0 * 8)
#define GH_PX_Y ((i16)GH_Y0 * 8)
#define GH_PX_W ((i16)GH_W * 8)
#define GH_PX_H ((i16)GH_H * 8)
#define GH_CORE_X (GH_PX_X + (GH_PX_W >> 1) - 16)   // the core's 32x32 top-left
#define GH_CORE_Y (GH_PX_Y + (GH_PX_H >> 1) - 20)

// Fist state in borrowed scratch (spawn_reach.h bytes 642..655), rebuilt by
// golem_huge_spawn. Per fist: ground x/y (world px, the 16x16 top-left),
// height above the ground, state, timer.
#define GH_FIST_BYTES 5
#define gh_fist(i)    (SCRATCH_GOLEM + (i) * GH_FIST_BYTES)
#define GH_FX 0
#define GH_FY 1
#define GH_FH 2
#define GH_FS 3
#define GH_FT 4
#define gh_glow         (SCRATCH_GOLEM[10])
#define gh_fists_loaded (SCRATCH_GOLEM[11])

// Fist states.
#define GH_REST   0
#define GH_TRACK  1
#define GH_DROP   2
#define GH_LANDED 3
#define GH_RETURN 4
#define GH_SWEEP  5

// A fist hurts while it drops, for its first frames on the ground, and while
// it sweeps (GH_HURT_LANDED frames of GH_LANDED_TICKS).
#define GH_LANDED_TICKS 36
#define GH_HURT_LANDED  6

// The statue is a wall to the hero while its Golem lives. After the kill
// it is scenery, so the reward at the core is in reach. gh_statue is raised
// by the arena draw that found the Golem, kept by a redraw of that same
// arena, and lowered by any other room draw; the magic value guards against
// another borrower's leftovers.
#define gh_statue       (SCRATCH_GOLEM[12])
#define GH_STATUE_UP    0xA5
#define gh_statue_room  (SCRATCH_GOLEM[13])   // run_state.room_counter of its arena
// gh_statue is tested first: it is one byte compare on the hero's step path,
// which test_arena_frame_time pins in every other arena.
#define GOLEM_STATUE_STANDS() (gh_statue == GH_STATUE_UP \
    && procgen_current_room_is_boss && large_boss_index < MAX_ENTITIES \
    && (entities[large_boss_index].flags & EF_ACTIVE) \
    && entities[large_boss_index].ai_data[2] == GOLEM_SKIN)
// 1 if a hero at (x, y) would stand in the standing statue. The feet box is
// the x+2..x+13, y+8..y+15 the tile probes use. Callers on the hero's step
// path test GOLEM_STATUE_FLAG first and keep the box in an out-of-line
// helper: inlined, SDCC hoists the box arithmetic above the flag test and
// every step pays for it (test_arena_frame_time, Wolfkin +0.007 a pass).
#define GOLEM_STATUE_FLAG() (gh_statue == GH_STATUE_UP)
#define GOLEM_STATUE_BOX(x, y) (GOLEM_STATUE_STANDS() \
    && (x) + 13 >= GH_PX_X && (x) + 2 < GH_PX_X + GH_PX_W \
    && (y) + 15 >= GH_PX_Y && (y) + 8 < GH_PX_Y + GH_PX_H)

// procgen: place the core on the sun-heart, reset the fists.
void golem_huge_spawn(entity_t *core) BANKED;
// room_draw_tilemap, every room: in a live Golem's arena (or the same arena
// after the kill) upload the torso tiles and palettes and draw it (tiles +
// bank-1 attributes); raise or lower the statue flag.
void golem_huge_stamp(void) BANKED;
// large_boss.c, for a huge Golem: the fists' contact test and their draw
// (8 OBJ from oam; returns the next free slot).
u8 golem_huge_contact(void) BANKED;
u8 golem_huge_draw(u8 oam) BANKED;
// 1 if a live huge Golem core is in the entity table.
u8 golem_huge_find(void) BANKED;
// boss_tick, every update: pin the core to the sun-heart and move the fists.
// While `busy` (a signature or the phase stagger) a resting fist does not
// start an attack.
void golem_huge_tick(entity_t *core, u8 busy) BANKED;

#endif

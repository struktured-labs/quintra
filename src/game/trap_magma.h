// Magma swells (#1374): patches of floor that surface into lava and sink
// back on a beat. Part of the dynamic hazard family (#1371), built on the
// room-trap framework (trap_hazards.c, #1152).
#ifndef QUINTRA_GAME_TRAP_MAGMA_H
#define QUINTRA_GAME_TRAP_MAGMA_H

#include <gb/gb.h>
#include "core/types.h"
#include "game/spawn_reach.h"

#define MAGMA_MAX 3

// Phases. Crust is the stage's cracked floor (BGT_FLOOR2) and safe; glow
// is the warning; molten costs a heart; cooling is safe again.
#define MAGMA_CRUST   0
#define MAGMA_GLOW    1
#define MAGMA_MOLTEN  2
#define MAGMA_COOLING 3

// Lengths in room passes (#1361: room timers count passes, not frames).
#define MAGMA_CRUST_PASSES   150
#define MAGMA_GLOW_PASSES     54
#define MAGMA_MOLTEN_PASSES   96
#define MAGMA_COOLING_PASSES  30

// WRAM is full. The swell count borrows reach_queue byte 667, which no
// other borrower uses during room play (the Riftwild fit maps reach it only
// inside procgen, and the boss arena's part body starts at 668), so the
// room frame can test it in every room. The swells themselves borrow bytes
// 608..626, which belong to the Kite Kennel, the stage pockets (the Tone
// Path's 620..641) and the boss arena's threat cues: none of those rooms
// ever has a swell, and trap_magma_prepare writes them only when it places
// one. spawn_reach.h lists every borrower.
// Playtest contract (scripts/test_trap_magma.py reads _reach_queue +
// MAGMA_SCRATCH_OFS and + MAGMA_COUNT_OFS): each swell's top-left tile,
// size in tiles, phase, passes left in the phase, and the boil clock.
typedef struct {
    u8 x[MAGMA_MAX];
    u8 y[MAGMA_MAX];
    u8 w[MAGMA_MAX];
    u8 h[MAGMA_MAX];
    u8 phase[MAGMA_MAX];
    u8 timer[MAGMA_MAX];
    u8 anim;
} magma_state_t;
#define MAGMA_SCRATCH_OFS 608
#define MAGMA_COUNT_OFS   667
extern u16 reach_queue[];
#define MAGMA_S ((magma_state_t *)((u8 *)reach_queue + MAGMA_SCRATCH_OFS))
#define magma_count (((u8 *)reach_queue)[MAGMA_COUNT_OFS])

// A spike wheel (trap_wheel.c, #1376) takes the same bytes in a room with
// no swells; magma_count == WHEEL_MARK says so. Playtest contract
// (scripts/test_trap_spike_wheel.py): the hub's top-left tile, the arm's
// angle (0 = north, clockwise in eighths), passes to the next step, the
// turn (+1 clockwise, 7 counter-clockwise) and the arm count (1 or 2).
typedef struct {
    u8 hx, hy;
    u8 angle;
    u8 timer;
    u8 dir;
    u8 arms;
} wheel_state_t;
#define WHEEL_MARK 0x80
// The beat in room passes: a step every WHEEL_STEP_PASSES (a turn in about
// six seconds), with the shadow of the next position up for the last
// WHEEL_SHADOW_PASSES of each.
#define WHEEL_STEP_PASSES    48
#define WHEEL_SHADOW_PASSES  24
#define WHEEL_S ((wheel_state_t *)((u8 *)reach_queue + MAGMA_SCRATCH_OFS))

// A thorn bloom (trap_thorn.c, #1383) takes the same bytes in a room with
// neither; magma_count == THORN_MARK says so. Playtest contract
// (scripts/test_trap_thorn.py): the pod's top-left tile, the step of the
// beat (THORN_REST ..), passes left in it, the ring's radius as drawn
// (0 = none), the side of its gap (0 north, 1 east, 2 south, 3 west), the
// repaint job in hand (THORN_JOB_*), the radius that job is drawing and
// the bloom's reach (3, or 2 in a room with no 8x8 open square).
typedef struct {
    u8 px, py;
    u8 step;
    u8 timer;
    u8 radius;
    u8 gap;
    u8 job;
    u8 want;
    u8 reach;
} thorn_state_t;
#define THORN_MARK 0x81
#define THORN_S ((thorn_state_t *)((u8 *)reach_queue + MAGMA_SCRATCH_OFS))
// The beat: rest, the pod's pulse (the telegraph), then one ring growing
// out a step at a time (radius 1, 2, 3), a hold, and back in (2, 1).
#define THORN_REST   0
#define THORN_PULSE  1
#define THORN_STEPS  7
#define THORN_PULSE_PASSES 56
// Repaint jobs, one a pass: a ring's top and bottom rows, then its sides.
#define THORN_JOB_NONE       0
#define THORN_JOB_ERASE_ROWS 1
#define THORN_JOB_ERASE_COLS 2
#define THORN_JOB_PAINT_ROWS 3
#define THORN_JOB_PAINT_COLS 4

// After trap_prepare_room (stage_event_prepare_room): zeroes the count on
// every room entry, then places swells in Ember Depths and later dungeons.
void trap_magma_prepare(void) BANKED;
// One room pass while magma_count is set: steps the swells, repaints at
// most one per pass and burns a hero whose feet are on molten lava.
// Returns 1 when the burn kills.
u8 trap_magma_tick(u8 feet_tile) BANKED;

#endif

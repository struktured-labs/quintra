// The Rift Sink (#1380): a rune seal on the floor that pulses as a warning,
// then pulls the hero toward it for a window. Part of the dynamic hazard
// family (#1371), built on the room-trap framework (trap_hazards.c, #1152).
#ifndef QUINTRA_GAME_TRAP_SINK_H
#define QUINTRA_GAME_TRAP_SINK_H

#include <gb/gb.h>
#include "core/types.h"
#include "game/trap_hazards.h"

// Phases. Rest is harmless; warn is the pulse; pull draws the hero in and
// the seal's centre costs a heart.
#define SINK_REST 0
#define SINK_WARN 1
#define SINK_PULL 2

// Lengths in room passes (#1361: room timers count passes, not frames).
#define SINK_REST_PASSES 180
#define SINK_WARN_PASSES  72
#define SINK_PULL_PASSES 120
// The first warning comes this many passes after entry.
#define SINK_FIRST_PASSES 120
// Art frames flip every 8 passes while warning or pulling (trap_sink.c
// shifts the timer by 3, so this must stay 8).
#define SINK_FRAME_PASSES   8

// The pull reaches this many tiles from the seal's centre (Chebyshev, at
// the hero's feet). Doors and the hero's arrival keep further away.
#define SINK_PULL_TILES     5
// The pull moves the hero one pixel on each axis per SINK_PULL_ACC of
// accumulated effective SPD: half the hero's own walking rate, so walking
// against it always wins (SPD is fifths of a pixel a frame). Under Slow it
// is halved again; under Stop there is none.
#define SINK_PULL_ACC      10
// The hurting core: the feet within this many pixels of the centre.
#define SINK_CORE_PX        4

// The seal's state, five bytes of WRAM (the stack reserve allows it; the
// reach_queue tail at 668 is read by the arena code outside boss rooms, so
// it cannot be borrowed). x is the seal's top-left tile + 1, 0 when the
// room has none: trap_floor_prepare clears it on every room build (the
// three door/portal build paths call stage_event_prepare_room), so the room frame's one-byte
// test never sees a stale seal. The Vault Hand's foyer warp builds a room
// without it; trap_reset_room (trap_hazards.c, #1395) clears the seal there.
// Playtest contract (scripts/test_trap_rift_sink.py reads _trap_sink).
typedef struct {
    u8 x;       // top-left tile + 1; 0 = no seal
    u8 y;       // top-left tile
    u8 phase;   // SINK_REST / SINK_WARN / SINK_PULL
    u8 timer;   // passes left in the phase
    u8 acc;     // pull accumulator (fifths of a pixel)
} trap_sink_t;
extern trap_sink_t trap_sink;

// After trap_prepare_room (stage_event_prepare_room): runs
// trap_magma_prepare, then clears the seal on every room build and places
// one in some Shadow Keep and later rooms.
void trap_floor_prepare(void) BANKED;
// One room pass while trap_sink.x is set: steps the beat, animates the
// seal, pulls the hero while it is open and hurts a hero at its centre.
// Returns 1 when the hurt kills.
u8 trap_sink_tick(void) BANKED;
// tiles_area.c streams rows and columns through trap_pit_flips while a
// room has pits or a seal: it flips the pit quarters and gives the seal ids
// their bank-1 crystal attribute (BGA_SINK). One test per streamed line,
// in a bank (11) that is nearly full.
#define TRAP_FLOOR_ATTRS_LIVE() (TRAP_PITS_LIVE() || trap_sink.x)

#endif

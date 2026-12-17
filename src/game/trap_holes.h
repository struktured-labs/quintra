// Floors with holes (#1379): pit fields, crumble cells and trapdoor panels.
// Built on the room-trap framework (trap_hazards.c, #1152): a field is 2-4
// of its 2x2 pit cells joined, and a few of those cells move.
#ifndef QUINTRA_GAME_TRAP_HOLES_H
#define QUINTRA_GAME_TRAP_HOLES_H

#include <gb/gb.h>
#include "core/types.h"

// Moving cells: crumble (cracks under the hero, falls away, re-forms) and
// hatch (a trapdoor panel on a beat). Each is one 2x2 cell of a field.
#define HOLE_MAX 4
#define HOLE_CRUMBLE 0
#define HOLE_HATCH   1

// Phases (low nibble of state; the kind is the high nibble).
#define HOLE_SHUT  0   // crumble intact / hatch closed: solid floor
#define HOLE_WARN  1   // crumble cracking / hatch about to open
#define HOLE_OPEN  2   // a lethal pit (BGT_PIT)

// Lengths in room passes (#1361).
#define CRUMBLE_CRACK_PASSES  30   // cracking, then it falls
#define CRUMBLE_OPEN_PASSES  180   // a pit, then it re-forms (hero off it)
#define HATCH_SHUT_PASSES    120
#define HATCH_WARN_PASSES     40   // the telegraph: hatch_warn art + a tick
#define HATCH_OPEN_PASSES     90
// Passes a cell waits when a body (enemy, pickup) is on it as it should
// open, or the hero is on a crumble pit as it should re-form.
#define HOLE_WAIT_PASSES      10

// The moving cells, 13 bytes of WRAM (the reach_queue trap scratch at
// 642..666 is full, and puzzle pockets own other borrowed bytes). count is
// zeroed on every room build (trap_prepare_room) and by the Vault
// Hand's foyer warp; the room frame reaches the tick only through
// trap_room_tick, which a boss room never calls, so boss frames pay nothing.
// Playtest contract (scripts/test_trap_pit_fields.py reads _trap_holes).
typedef struct {
    u8 cell[HOLE_MAX];    // top-left tile x >> 1 | (y >> 1) << 4
    u8 state[HOLE_MAX];   // kind << 4 | phase
    u8 timer[HOLE_MAX];   // passes left in the phase
    u8 count;
} trap_holes_t;
extern trap_holes_t trap_holes;

// trap_prepare_room, once the room rules pass: lays `want` pit fields
// (each counts as one pit in trap_pit_count) and their moving cells.
// stage is the dungeon index (bosses beaten, capped at 8); field_seed and
// cell_seed are trap_hash(TRAP_SALT_HOLE_FIELD) and (..._CELL).
void trap_holes_place(u8 stage, u8 want, u8 field_seed, u8 cell_seed) BANKED;
// trap_room_tick, while trap_holes.count is set: cracks a crumble cell the
// feet are on, steps every cell's beat and repaints at most one a pass;
// none when `painted` (a wall trap already waited for VBlank this pass).
void trap_holes_tick(u8 feet_tile, u8 painted) BANKED;

// trap_hazards.c's climb_out: a four-way step off a hazard that, unlike
// room_stumble_off_hazard, also refuses a moving cell.
void trap_holes_stumble_off(void) BANKED;

#endif

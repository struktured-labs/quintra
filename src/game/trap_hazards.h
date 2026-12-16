// Room traps: pits you can walk into and spikes that poke out of walls.
#ifndef QUINTRA_GAME_TRAP_HAZARDS_H
#define QUINTRA_GAME_TRAP_HAZARDS_H

#include <gb/gb.h>
#include "core/types.h"
#include "render/tiles.h"

// Pits are 2x2 holes. Their top-left tile sits on an even column and row,
// so one quarter tile drawn with CGB X/Y flips makes the whole rimmed hole.
// The quarter lives in VRAM bank 1 (0x08, see BGT_PIT) and wears the amber
// danger palette that spikes use, so a deadly pit never reads as a
// Riftwild hook gap (a plain black hole).
#define TRAP_PIT_ATTR(x, y) ((u8)(BGPAL_CRACK | 0x08u \
    | (((x) & 1) ? 0x20u : 0u) | (((y) & 1) ? 0x40u : 0u)))

// A moving hole cell's quarter (BGT_CRUMBLE..BGT_HATCH_WARN, #1379) takes
// the same flips in the floor palette its art was drawn for.
#define TRAP_HOLE_ATTR(x, y) ((u8)(BGPAL_FLOOR | 0x08u \
    | (((x) & 1) ? 0x20u : 0u) | (((y) & 1) ? 0x40u : 0u)))

#define TRAP_PIT_MAX  3   // #1152's own pits; fields (#1379) add up to 2
#define TRAP_WALL_MAX 4

// WRAM is full, so the trap state borrows reach_queue bytes 642..666
// (spawn_reach.h lists every borrower). The flood never queues past byte
// 607, the Tone Path pocket ends at 641, the Riftwild fit maps run only
// inside procgen (before trap_prepare_room) and the boss arena's part body
// starts at 668. The scrolling boss arena and the Colossus parts share
// these bytes, but only in a boss room, where traps never run:
// trap_prepare_room writes nothing there and the room frame skips the
// trap tick. Everywhere else trap_prepare_room rebuilds all of it on entry.
// Playtest contract (read by scripts/test_trap_hazards.py at
// _reach_queue + TRAP_SCRATCH_OFS): the last spot the hero stood on solid
// ground, counts, each wall trap's site, and its state byte, the facing in
// bits 2..3 and the phase in bits 0..1 (0 idle, 1 warning, 2 spikes out).
typedef struct {
    ppos_t safe_x, safe_y;
    u8 pit_count;
    u8 wall_count;
    u8 wall_x[TRAP_WALL_MAX];
    u8 wall_y[TRAP_WALL_MAX];
    u8 wall_state[TRAP_WALL_MAX];   // dir << 2 | phase
    u8 wall_timer[TRAP_WALL_MAX];
    u8 world_w, world_h;
    u8 fall_grace;      // frames a climbed-out hero bumps off pit edges
} trap_state_t;
#define TRAP_SCRATCH_OFS 642
extern u16 reach_queue[];
#define TRAP_S ((trap_state_t *)((u8 *)reach_queue + TRAP_SCRATCH_OFS))
#define trap_safe_x     (TRAP_S->safe_x)
#define trap_safe_y     (TRAP_S->safe_y)
#define trap_pit_count  (TRAP_S->pit_count)
#define trap_wall_count (TRAP_S->wall_count)
#define trap_wall_x     (TRAP_S->wall_x)
#define trap_wall_y     (TRAP_S->wall_y)
#define trap_wall_state (TRAP_S->wall_state)
#define trap_wall_timer (TRAP_S->wall_timer)

// After the room's terrain, law and stage event are authored, and before
// enemy spawns are repaired (an enemy on a pit is moved off it).
void trap_prepare_room(void) BANKED;
// One room frame while the room has traps: steps the wall traps, records
// the hero's last solid footing and handles a fall when the feet centre
// (feet_tile) is on a pit. Returns 1 when the fall kills.
u8 trap_room_tick(u8 feet_tile) BANKED;

// Trap pits are 2x2 holes drawn from one flipped quarter (TRAP_PIT_ATTR).
// Seam streams run near the frame budget, so a wide-field line gets its
// pit flips in a second pass, only while this room has pits: a test on
// every streamed tile cost a seam step (test_continuous_districts). A boss
// room never has pits; its arena camera shares the trap bytes, so its
// count is not read there. Needs game/procgen.h.
#define TRAP_PITS_LIVE() (!procgen_current_room_is_boss && trap_pit_count)
// tiles/attrs: one hardware BG line (32 cells, rotated by the BG origin).
// `line` is that row's logical y, or the column's logical x when `column`.
void trap_pit_flips(const u8 *tiles, u8 *attrs, u8 line, u8 column) BANKED;

// A 16x16 body at (x, y) whose feet box (x+2..x+13, y+8..y+15) touches a
// trap pit. A 2x2 pit cannot touch that box without covering one of its
// corners. The hero's pose test (room_player_position_clear) lets a body
// hang out over a pit, because the hero may step in and fall; a monster
// using that test must not (spawn repair, caster blinks, ground walking).
// Defined in trap_holes.c (bank 47): trap_hazards.c's bank is near full.
u8 trap_body_over_pit(i16 x, i16 y) BANKED;

// Flyers and Rift Hook holders cross pits (the same rule as other holes).
#define TRAP_HERO_CROSSES_PITS() (player.class_id == 2 \
    || (player.waygear_owned & WAYGEAR_BIT(WAYGEAR_HOOK)))

// trap_hash salts. The registry is on #1371: 0..2 #1152, 3..5 #1384,
// 6..7 pendulum, 8..9 sentry, 10..11 drift lanes, 12..13 Rift Sink,
// 14..15 pit fields, 16..19 magma and wheels, 20..21 fault lines,
// 22..23 pivot floors, 26..27 thorns.
#define TRAP_SALT_HOLE_FIELD  14   // trap_holes.c (#1379)
#define TRAP_SALT_HOLE_CELL   15

#endif

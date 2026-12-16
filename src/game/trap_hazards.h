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

#define TRAP_PIT_MAX  3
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
// It also gives the Rift Sink's seal tiles their attribute (trap_sink.h's
// TRAP_FLOOR_ATTRS_LIVE runs it while a room has pits or a seal).
void trap_pit_flips(const u8 *tiles, u8 *attrs, u8 line, u8 column) BANKED;

// Flyers and Rift Hook holders cross pits (the same rule as other holes).
#define TRAP_HERO_CROSSES_PITS() (player.class_id == 2 \
    || (player.waygear_owned & WAYGEAR_BIT(WAYGEAR_HOOK)))

// For the timed floor hazards (trap_magma.c, #1374): #1152's room
// exclusions (traps_allowed) and its run-seed hash (trap_hash).
u8 trap_room_allowed(void) BANKED;
u8 trap_seed(u8 salt) BANKED;
// trap_hash / trap_seed salts, one per independent roll, so no two hazards
// draw the same value from one room. Keep this list the single source:
//   0..2   room trap roll, pits, wall spikes (#1152)
//   3..5   crusher/shear roll, door shears, crusher presses (#1384)
//   6      pendulum blades (#1375)
//   8..9   Glare Sentry roll and placement (#1377)
//   10..11 Rift Sink roll and placement (below, #1380)
//   7, 12..15  free for the hazards still to come
//   16..   the timed floor hazards below
#define TRAP_SALT_MAGMA_ROLL   16   // trap_magma.c (#1374)
#define TRAP_SALT_MAGMA_PLACE  17
#define TRAP_SALT_WHEEL_ROLL   18   // trap_wheel.c (#1376)
#define TRAP_SALT_WHEEL_PLACE  19
#define TRAP_SALT_SINK_ROLL    10   // trap_sink.c (#1380)
#define TRAP_SALT_SINK_PLACE   11
//   20..23 fault lines (#1382), pivot floors (#1378); 24..25 left for drift
//   lanes (#1381), whose first claim (10/11) the Rift Sink holds (#1371)
#define TRAP_SALT_THORN_ROLL   26   // trap_thorn.c (#1383)
#define TRAP_SALT_THORN_PLACE  27

#endif

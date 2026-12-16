// Room traps: pits you can walk into, spikes that poke out of walls,
// crusher presses that slam down on a beat and blade shears by doorways.
#ifndef QUINTRA_GAME_TRAP_HAZARDS_H
#define QUINTRA_GAME_TRAP_HAZARDS_H

#include <gb/gb.h>
#include "core/types.h"
#include "render/tiles.h"

// Pits are 2x2 holes. Their top-left tile sits on an even column and row,
// so one quarter tile drawn with CGB X/Y flips makes the whole rimmed hole.
// The quarter lives in VRAM bank 1 (0x08, see BGT_PIT).
#define TRAP_PIT_ATTR(x, y) ((u8)(BGPAL_FLOOR | 0x08u \
    | (((x) & 1) ? 0x20u : 0u) | (((y) & 1) ? 0x40u : 0u)))

#define TRAP_PIT_MAX  3
#define TRAP_WALL_MAX 4

#define TRAP_KIND_WALL   0x00
#define TRAP_KIND_PRESS  0x10
#define TRAP_KIND_SHEARS 0x20
#define TRAP_KIND_PENDULUM 0x30
#define TRAP_KIND_MASK   0x30
#define TRAP_IN_LANE     0x40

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
// The wall slots also hold the timed hazards (#1371): bits 4..5 are the
// kind (TRAP_KIND_*). A crusher press (#1372) keeps its 2x2 footprint's
// top-left in wall_x/y, phases 0 up, 1 warning, 2 down. Door shears (#1373)
// keep the blade housing's anchor in wall_x/y and their run direction in
// bits 2..3 (in_dx/in_dy order: down, up, right, left); phases 0 resting
// (armed once the timer passes the rest), 1 warning, 2 run out and hold,
// 3 drawing back; bit 6 remembers that the hero stood in the doorway lane
// last frame, so only stepping into the lane sets them off. A pendulum
// blade (#1375) keeps its pivot tile in wall_x/y (the swing's centre is the
// pivot tile's bottom-right corner), its axis in bit 2 (0: the blade swings
// along y, across an east-west lane; 1: along x), and its beat in
// wall_timer (0..PEND_PERIOD-1); trap_pend_live is its slot + 1, or 0.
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

// The pendulum (#1375) owns OAM 34..39: the pivot, the 2x2 head and a chain
// link. The entity pass and the line cap stop below it while one is live
// (entity_draw_core.h, oam_cap.c). trap_pend_live is the pendulum's wall
// slot + 1, or 0: a plain WRAM byte, not a scratch byte, so the per-frame
// test is one load (the boss arena's frame budget has no slack, #1257).
// trap_prepare_room clears it on every room build, boss rooms included.
#define PEND_OAM_LO 34
extern u8 trap_pend_live;
#define TRAP_PEND_LIVE() (trap_pend_live)
// trap_pendulum.c (bank 43): placed last in trap_prepare_room, in a free
// wall slot; stepped by trap_wall_tick (returns 1 on a fatal hit); drawn
// by room_draw_overlays, last, so its cells win.
void trap_pendulum_place(u8 seed) BANKED;
u8 trap_pendulum_tick(u8 i) BANKED;
void trap_pendulum_draw(void) BANKED;

// Flyers and Rift Hook holders cross pits (the same rule as other holes).
#define TRAP_HERO_CROSSES_PITS() (player.class_id == 2 \
    || (player.waygear_owned & WAYGEAR_BIT(WAYGEAR_HOOK)))

#endif

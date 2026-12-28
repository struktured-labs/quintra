// Room traps: pits you can walk into, spikes that poke out of walls,
// crusher presses that slam down on a beat and blade shears by doorways.
#ifndef QUINTRA_GAME_TRAP_HAZARDS_H
#define QUINTRA_GAME_TRAP_HAZARDS_H

#include <gb/gb.h>
#include "core/types.h"
#include "render/tiles.h"
#include "game/trap_sentry.h"

// Pits are 2x2 holes. Their top-left tile sits on an even column and row, so
// parity and the neighbours give each tile its edge (trap_pit_look).
// A moving hole cell's quarter (BGT_CRUMBLE..BGT_HATCH_WARN, #1379) takes
// the same flips in the floor palette its art was drawn for.
#define TRAP_HOLE_ATTR(x, y) ((u8)(BGPAL_FLOOR | 0x08u \
    | (((x) & 1) ? 0x20u : 0u) | (((y) & 1) ? 0x40u : 0u)))

#define TRAP_PIT_MAX  3   // #1152's own pits; fields (#1379) add up to 2
#define TRAP_WALL_MAX 4

#define TRAP_KIND_WALL   0x00
#define TRAP_KIND_PRESS  0x10
#define TRAP_KIND_SHEARS 0x20
#define TRAP_KIND_PENDULUM 0x30
#define TRAP_KIND_PIVOT  0x80   // bit 7: the two-bit kind field is full
#define TRAP_KIND_FAULT  0x90   // bit 7 with the press bit (#1382)
#define TRAP_KIND_MASK   0xB0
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
    u8 fall_grace;      // frames a climbed-out hero bumps off pit edges;
                        // from TRAP_TEETER the teeter, from TRAP_FALL the fall
} trap_state_t;
#define TRAP_TEETER       0x80u
#define TRAP_FALL         0xD0u // falling, from here to TRAP_FALL + its ticks
#define TRAP_FALL_TICKS   28u
#define TRAP_TEETER_TICKS 24u   // pushing over the lip this long is a fall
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

// The placers' floor map (#1438). trap_prepare_room starts it before its
// first placer: bit x of row y (byte x >> 3, bit x & 7) is set while tile
// (x, y) is plain floor and, in a large room, not a Law cell, which is the
// test the placers' site rings made one room_tile_at_px call a tile for.
// Every placement write (set_raw here and in trap_holes.c) keeps it in step,
// so a later placer reads the floor an earlier one left. Live only inside
// trap_prepare_room's own placers (trap_floor_bits_live); the floor
// hazards' sweep (tf_find_sweep, #1490) only reads it, after restarting it
// (trap_floor_restart) so its rows rebuild from the tiles.
// A row is built the first time a placer tests it (trap_floor_row_built).
// The map is a cache, rebuilt from the tiles on every use, so it borrows
// reach_queue bytes 364..518 (#1499, spawn_reach.h's table): it is read and
// written only inside stage_event_prepare_room (trap_prepare_room's placers
// and the sweeps), which runs no other borrower of those bytes. Writes
// outside placement test trap_floor_bits_live first, a WRAM byte that is 0
// whenever stage_event_prepare_room is not running.
// scripts/check_queue_leases.py checks the lease at link time.
#define TRAP_FLOOR_ROWS 31
#define TRAP_FLOOR_BITS_OFS  364     // 31 x 4 = 124 bytes, 364..487
#define TRAP_FLOOR_BUILT_OFS 488     // 31 bytes, 488..518
// Row y of trap_floor_bits: 4 bytes, bit x & 7 of byte x >> 3. (SDCC
// rejects a cast to a pointer to an array, so rows are addressed directly.)
#define TRAP_FLOOR_BITS_ROW(y) ((u8 *)reach_queue + TRAP_FLOOR_BITS_OFS + ((u8)(y) << 2))
#define trap_floor_row_built ((u8 *)reach_queue + TRAP_FLOOR_BUILT_OFS)
extern u8 trap_floor_bits_live;
void trap_floor_row(u8 y) BANKED;
// The sweep's read-only use (tf_find_sweep, #1490): restart the map from
// the tiles, then test boxes (x1 < 32, y1 < TRAP_FLOOR_ROWS) against it.
void trap_floor_restart(void) BANKED;
u8 trap_floor_box_ok(u8 x0, u8 y0, u8 x1, u8 y1) BANKED;
// The tiles wall slot i (< trap_wall_count) ever touches, as an inclusive
// box written to box[0..3] (x0, y0, x1, y1); an unknown kind answers the
// whole room. For hazards placed after the traps (trap_drift.c, #1381).
void trap_slot_box(u8 i, u8 *box) BANKED;
// 1 when tiles x0..x1, y0..y1 touch no wall slot's box and no sentry dome:
// the swells', wheel's and thorn bloom's site test (#1439). A slot kind
// trap_slot_box does not know claims the whole room, so it fails every box.
u8 trap_box_clear(u8 x0, u8 y0, u8 x1, u8 y1) BANKED;
// One room frame while the room has traps: steps the wall traps, records
// the hero's last solid footing and handles a fall when the feet centre
// (feet_tile) is on a pit. Returns 1 when the fall kills.
u8 trap_room_tick(u8 feet_tile) BANKED;
// Its pit part (trap_fall.c): 1 when the hero has fallen to their death.
u8 trap_pit_step(void) BANKED;
// The tile the map shows at pit tile x, y; *attr gets its attribute.
u8 trap_pit_look(u8 x, u8 y, u8 *attr) BANKED;
// Shows the pits in the ring round a 2x2 cell again: one beside it changed.
void trap_pit_ring(u8 x, u8 y) BANKED;
void trap_pit_art(void) BANKED;     // the edge tiles, at every dungeon room entry
// Each pass in a room with pits: the specks falling inside, and the first
// time in a run that the hero comes near one, a word on the HUD.
void trap_pit_live(void) BANKED;
void trap_fall_draw(void) BANKED;   // after the hero: the wobble and the fall
extern u8 trap_pit_told;            // the run that has had its word
// Drops every room hazard's live state (all of them, not only this file's)
// without laying new ones: the Vault Hand's foyer warp, a room build that
// skips the hazards' prepares (#1395). Call it after the build.
void trap_reset_room(void) BANKED;

// Trap pits are 2x2 holes with drawn edges (trap_pit_look).
// Seam streams run near the frame budget, so a wide-field line gets its
// pit flips in a second pass, only while this room has pits: a test on
// every streamed tile cost a seam step (test_continuous_districts). A boss
// room never has pits; its arena camera shares the trap bytes, so its
// count is not read there. Sentry domes (#1377) take the same pass: they
// are drawn from one flipped quarter too. Needs game/procgen.h.
#define TRAP_PITS_LIVE() (!procgen_current_room_is_boss \
    && (u8)(trap_pit_count | trap_sentry_count))
// tiles/attrs: one hardware BG line (32 cells, rotated by the BG origin).
// `line` is that row's logical y, or the column's logical x when `column`.
// It also gives the Rift Sink's seal tiles their attribute (trap_sink.h's
// TRAP_FLOOR_ATTRS_LIVE runs it while a room has pits or a seal).
void trap_pit_flips(u8 *tiles, u8 *attrs, u8 line, u8 column) BANKED;

// trap_hash salts, one per independent roll, so no two hazards share a
// roll (the hazard map on #1371): 0..2 pits/wall spikes, 3..5 crushers and
// door shears, 6/7 pendulum, 8/9 sentry (#1398), 10/11 rift sink / drift
// lanes, 16..19 magma and spike wheels, 20/21 fault lines, 22/23 pivot
// floors.
#define TRAP_SALT_FAULT_ROLL   20
#define TRAP_SALT_FAULT_PLACE  21
#define TRAP_SALT_PIVOT_ROLL   22
#define TRAP_SALT_PIVOT_PLACE  23

// The pendulum (#1375) owns OAM 34..39: the pivot, the 2x2 head and a chain
// link, drawn by trap_pendulum_draw in room_draw's build, after the entity
// pass and before the overlays and the line cap (#1631). While one is live
// entity_oam_top (entity.h) is 34, so the entity pass and the line cap stop
// below it. trap_pend_live is the pendulum's wall slot + 1, or 0: a plain
// WRAM byte, cleared with entity_oam_top on every room build, boss rooms
// included, so a boss room pays nothing per frame (#1257's frame budget).
#define PEND_OAM_LO 34
extern u8 trap_pend_live;
// trap_pendulum.c (bank 48): placed last in trap_prepare_room, in a free
// wall slot; stepped by trap_wall_tick (returns 1 on a fatal hit) and drawn
// by trap_pendulum_draw from room_draw.
void trap_pendulum_place(u8 seed) BANKED;
u8 trap_pendulum_tick(u8 i) BANKED;
// Draws the pose the tick last stepped to; call only while trap_pend_live.
void trap_pendulum_draw(void) BANKED;

// trap_fault.c (bank 42): a fault line (#1382), placed last in
// trap_prepare_room and stepped by trap_wall_tick (returns 1 on a fatal
// hit). It writes the BG map only, never the tile store.
void trap_fault_place(u8 seed) BANKED;
u8 trap_fault_tick(u8 i) BANKED;
// A live event goes back to idle (the resume's redraw wiped its warning).
void trap_fault_resume(void) BANKED;

// trap_pivot.c (bank 42): a pivot floor (#1378), placed in trap_prepare_room
// and stepped by trap_wall_tick. trap_pivot_live is its wall slot + 1, or
// 0; the room resume re-uploads its rail art (trap_set_piece_resume).
extern u8 trap_pivot_live;
void trap_pivot_place(u8 seed) BANKED;
void trap_pivot_tick(u8 i) BANKED;
// The Pack-screen return: the pivot's rail art, and trap_fault_resume.
void trap_set_piece_resume(void) BANKED;

// Monsters keep off pits and live magma through trap_magma.h's
// trap_monster_step_blocked / trap_monster_floor_blocked (#1415).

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
//   6..7   pendulum blades (#1375)
//   8..9   stone guardian roll and placement (#1377)
//   10..11 drift lanes (#1381, below)
//   12..13 Rift Sink roll and placement (below, #1380)
//   14..15 pit fields (#1379)
//   16..19 the timed floor hazards below
//   20..21 fault lines (#1382), 22..23 pivot floors, 26..27 thorns;
//   24..25 free. #1371 keeps the same list.
#define TRAP_SALT_MAGMA_ROLL   16   // trap_magma.c (#1374)
#define TRAP_SALT_MAGMA_PLACE  17
#define TRAP_SALT_WHEEL_ROLL   18   // trap_wheel.c (#1376)
#define TRAP_SALT_WHEEL_PLACE  19
#define TRAP_SALT_DRIFT_ROLL   10   // trap_drift.c (#1381)
#define TRAP_SALT_DRIFT_PLACE  11
#define TRAP_SALT_SINK_ROLL    12   // trap_sink.c (#1380)
#define TRAP_SALT_SINK_PLACE   13
#define TRAP_SALT_THORN_ROLL   26   // trap_thorn.c (#1383)
#define TRAP_SALT_THORN_PLACE  27
#define TRAP_SALT_HOLE_FIELD  14   // trap_holes.c (#1379)
#define TRAP_SALT_HOLE_CELL   15

#endif

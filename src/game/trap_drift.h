// Drift lanes (#1381): bands of chevron floor that carry the hero and
// walking enemies, and flip direction on a telegraphed beat. Part of the
// dynamic hazard family (#1371), built on the room-trap framework
// (trap_hazards.c, #1152).
#ifndef QUINTRA_GAME_TRAP_DRIFT_H
#define QUINTRA_GAME_TRAP_DRIFT_H

#include <gb/gb.h>
#include "core/types.h"
#include "game/spawn_reach.h"

#define DRIFT_MAX       2   // lanes a room
#define DRIFT_LEN_MIN   6   // tiles along the lane; every lane is 2 wide
#define DRIFT_LEN_SPAN  5   // so 6..10

// The beat counts room passes in units of 8 (#1361: timers count passes,
// not frames, so lag never shortens a warning). All lanes in a room share
// one beat: DRIFT_BEAT_UNITS units (320 passes, ~5.3 s) a direction, the
// last DRIFT_BEAT_UNITS - DRIFT_WARN_UNIT of them (64 passes, ~1 s) the
// warning, when the chevrons flash the coming direction and a tick sounds.
#define DRIFT_BEAT_UNITS 40
#define DRIFT_WARN_UNIT  32

// WRAM is full, so the whole state is one borrowed byte, reach_queue 641,
// the lanes themselves living in the tilemap (BGT_DRIFT_H / BGT_DRIFT_V).
// 641 is also the Tone Path pocket's last field (tone_room.h `inside`, only
// ever 0 or 1), so the live mark is bit 7, which the pocket never sets,
// and trap_drift_prepare leaves the byte alone while the pocket is live
// (rime_live 7). The Riftwild fit maps write it only inside procgen; the
// tick drops it in the Riftwild. spawn_reach.h lists every borrower.
// Playtest contract (scripts/test_trap_drift.py reads _reach_queue +
// DRIFT_STATE_OFS): bit 7 live, bit 6 the drift runs toward -x / -y (left,
// up), bits 0..5 the beat in units of 8 passes (0..DRIFT_BEAT_UNITS-1).
#define DRIFT_STATE_OFS 641
#define DRIFT_LIVE      0x80
#define DRIFT_NEG       0x40
#define DRIFT_BEAT_MASK 0x3F
extern u16 reach_queue[];
#define drift_state (((u8 *)reach_queue)[DRIFT_STATE_OFS])

// At the end of procgen_repair_enemy_spawns, after the traps and magma
// swells (stage_event_prepare_room) and once every spawn is settled: clears
// the byte on every room build, then lays lanes in Golden Temple and later
// dungeons.
void trap_drift_prepare(void) BANKED;
// One room pass while (drift_state & DRIFT_LIVE): steps the beat, scrolls
// and flashes the chevrons and carries the hero (whose feet centre is on
// feet_tile) and every walking enemy standing on a lane.
void trap_drift_tick(u8 feet_tile) BANKED;

#endif

#ifndef QUINTRA_GAME_STAGE_GATE_H
#define QUINTRA_GAME_STAGE_GATE_H
// Two-A confirm before leaving the village or taking a Riftwild arch into
// a new stage (#282). See stage_gate.c.
#include "core/types.h"

enum {
    STAGE_GATE_IDLE = 0,
    STAGE_GATE_ASKED,     // "A+A GO" shown, waiting for the first A
    STAGE_GATE_ARMED,     // "AGAIN" shown, the next A goes
    STAGE_GATE_GO         // confirmed: the next transition check passes
};

extern u8 stage_gate_state;
extern u8 door_bump_cd;   // room.c

u8 room_door_direction(u8 x, u8 y) BANKED;
// Locked doorway: hold the hero at the edge, bump at most every 20 frames.
void room_hold_at_door(u8 dir, u8 sound, u8 shake_frames) BANKED;

// At a stage transition: 1 = hold here (asks on the first call),
// 0 = confirmed, go (and resets the gate).
u8 stage_gate_hold(void) BANKED;
// Village arrival screen, leaving north/south: stage_gate_hold plus
// standing the hero at the arch. 1 = held.
u8 stage_gate_town_hold(u8 dir) BANKED;
// While asked/armed: A arms then confirms; other presses disarm; stepping
// off cancels. Takes A and B out of the frame's input, except an A that a
// resident in reach will answer (room.c's dialog check still sees it).
void stage_gate_input(u8 *keys, u8 *pressed) BANKED;

#endif

#ifndef QUINTRA_GAME_ROOM_CAPS_H
#define QUINTRA_GAME_ROOM_CAPS_H

#include "core/types.h"

// Procgen's pick through the ordinary stage 1-2 room caps (Facet Ram 2,
// Hornet 6 / Easy 4; #1010, #1025): eid, the room's other roster species,
// or the stage filler. capped_pick(CAPPED_PICK_RESET) starts a room's count;
// call it after the room's roster is prepared (it turns a Hornet brood into
// a Hornet pair).
#define CAPPED_PICK_RESET 0xFF
u8 capped_pick(u8 eid) BANKED;

#endif

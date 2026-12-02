#ifndef QUINTRA_GAME_PACK_LEADER_H
#define QUINTRA_GAME_PACK_LEADER_H

#include "core/types.h"

// 1 while the room being built holds an ordinary pack that must have exactly
// one visible leader (alpha or elite) once it has three or more bodies.
extern u8 procgen_pack_leader_wanted;

// Promote the first enemy to alpha if the wanted pack has three or more
// bodies and no leader. Uses no RNG; safe to call after any spawn pass.
void procgen_ensure_pack_leader(void) BANKED;

#endif

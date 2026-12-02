#ifndef QUINTRA_FOYER_FLOOR_H
#define QUINTRA_FOYER_FLOOR_H

#include "core/types.h"

// In a stage foyer, replace a specialist over its per-room cap with an
// ordinary enemy at the same tile. Returns 1 if the slot was handled (the
// specialist is gone and a replacement was spawned), 0 if the caller should
// simply despawn it.
u8 foyer_replace_specialist(u8 slot) BANKED;

#endif

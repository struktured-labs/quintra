#ifndef QUINTRA_GAME_COMBAT_CUT_H
#define QUINTRA_GAME_COMBAT_CUT_H

#include "core/types.h"
#include "game/spawn_reach.h"

// The shot sweep's melee cut list (combat_cut.c, #925). cut_list_ok = 0
// drops it; the next cutting blade rebuilds it.
extern u8 cut_list_ok;
// Rows of CUT_ROW bytes: slot, kind, x, x + w, y, y + h.
#define CUT_ROW 6
#define CUT_SLOT(k) (SCRATCH_CUT_LIST[(u8)((k) * CUT_ROW)])

void combat_cut_collect(void) BANKED;
// Rebuild after a slot changed; the first list index past slot j.
u8 combat_cut_collect_after(u8 j) BANKED;
// Next list index >= k the cutting shot i may act on, or 0xFF.
u8 combat_next_cut_candidate(u8 i, u8 k) BANKED;

#endif

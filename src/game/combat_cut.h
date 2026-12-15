#ifndef QUINTRA_GAME_COMBAT_CUT_H
#define QUINTRA_GAME_COMBAT_CUT_H

#include "core/types.h"
#include "game/entity.h"
#include "game/spawn_reach.h"

// The shot sweep's melee cut list (combat_cut.c, #925). cut_list_ok = 0
// drops it; the next cutting blade rebuilds it.
extern u8 cut_list_ok;
// Rows of CUT_ROW bytes: slot, kind, x, x + w, y, y + h.
#define CUT_ROW 6
// Row kinds (row[1]).
#define CUT_BYTE   0    // box cached on the byte grid
#define CUT_ALWAYS 1    // giant / Hexa body: its own overlap test in combat.c
#define CUT_SIGNED 2    // off the byte grid: signed 16-bit test, live
#define CUT_SLOT(k) (SCRATCH_CUT_LIST[(u8)((k) * CUT_ROW)])

void combat_cut_collect(void) BANKED;
// Rebuild after a slot changed; the first list index past slot j.
u8 combat_cut_collect_after(u8 j) BANKED;
// Next list index >= k the cutting shot i may act on, or 0xFF.
u8 combat_next_cut_candidate(u8 i, u8 k) BANKED;
// #1166: 1 when no listed body can act on any byte-grid box inside
// [x0, x1) x [y0, y1): no ordinary row overlaps it and the giant's box
// misses it. A Hexa core or an off-grid row answers 0. The list must be
// built (cut_list_ok).
u8 combat_cut_union_quiet(u8 x0, u8 x1, u8 y0, u8 y1) BANKED;
// #1166: siblings of a quiet plain stab lead the sweep may skip, or 0.
u8 combat_stab_sweep_quiet(entity_t *shot) BANKED;

#endif

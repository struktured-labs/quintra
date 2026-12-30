#ifndef QUINTRA_GOLEM_CELLS_H
#define QUINTRA_GOLEM_CELLS_H
// The Sun Golem's fists, bear and idols may flicker on a crowded line (#1991),
// and so may the Blood Hydra's necks and heads (#1880).
//
// They were drawn before the generic pass, where oam_cap never hides a cell.
// #1742 kept the resting fists on rows that left every line at 10 OBJs or
// fewer, but the bear (#1908) is three more cells on a fist's row: the hero,
// two resting fists, a fist in its swing and the bear's row came to 11, and
// the hardware dropped the last of them (Easy, Corvin and Picsean, lane 1's
// QA pass #1991). No layout keeps a moving fist and a walking bear off every
// line.
//
// So while the fists are apart, large_boss_draw calls this first: the boss
// bar takes its cells ahead of them and the generic range starts after the
// bar. The fists, the bear and the idols then join the enemies and shots in
// oam_cap's round robin. The hero and the bar are never hidden; the fused
// giant (FU_AIM and on) is a body and stays before the generic range.
// entity_draw_core.h draws the bar itself only when this has not.
#include <gb/gb.h>
#include "core/types.h"

u8 golem_cells_first(u8 oam) BANKED;

// The same for a boss drawn wholly in sprites that are not a body: the bar
// first, then the generic range starts. The Blood Hydra's necks, heads and
// stump glows (#1880): the hero, five neck segments, a head's open-jaw row
// and a stump glow came to 11 on a line in the Normal Picsean fight, and
// none of them could be hidden.
u8 boss_cells_first(u8 oam) BANKED;

#endif

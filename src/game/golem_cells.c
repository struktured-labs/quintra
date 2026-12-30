#pragma bank 68   /* pinned: banks 1-63 are full (CLAUDE.md) */
// See golem_cells.h.
#include <gb/gb.h>
#include "core/types.h"
#include "game/boss_bar.h"
#include "game/golem_cells.h"
#include "game/golem_fuse.h"
#include "game/oam_cap.h"

u8 boss_cells_first(u8 oam) BANKED {
    if (boss_bar_on) oam = boss_bar_draw(oam);
    oam_cap_gen_lo = oam;
    return oam;
}

u8 golem_cells_first(u8 oam) BANKED {
    if (sg_fuse >= FU_AIM) return oam;   // the fused giant is a body: kept
    return boss_cells_first(oam);
}

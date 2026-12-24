#pragma bank 15   // #1465: out of bank 0, which sat under its 384-byte floor
// The stage BG palettes, from STAGE_PAL_INIT (src/generated/stages.h). Cold
// data: room entry, the pause dim and the note-plate slide handoff read it,
// never an ISR or a frame loop. A caller in another bank cannot read this
// bank's data, so it gets a copy.

#include <gb/gb.h>
#include <string.h>

#include "core/types.h"
#include "stages.h"
#include "game/stage_pal.h"

static const u16 stage_pal_tab[N_STAGES][4][4] = STAGE_PAL_INIT;

void stage_pal_get(u8 stage, u16 dst[4][4]) BANKED {
    if (stage >= N_STAGES) stage = N_STAGES - 1;
    memcpy(dst, stage_pal_tab[stage], sizeof(stage_pal_tab[0]));
}

void stage_pal_get_row(u8 stage, u8 row, u16 dst[4]) BANKED {
    if (stage >= N_STAGES) stage = N_STAGES - 1;
    memcpy(dst, stage_pal_tab[stage][row & 3], sizeof(stage_pal_tab[0][0]));
}

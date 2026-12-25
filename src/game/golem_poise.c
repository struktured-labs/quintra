#pragma bank 60   /* pinned: golem_fists.c's bank has no room */
// Two small ones of golem_fists.c's (#1742): how many fists are off their rest, and the
// tremble as a Judgment closes.
#include <gb/gb.h>

#include "core/types.h"
#include "game/golem_fuse.h"
#include "game/golem_huge.h"
#include "game/sun_golem.h"

static u8 *fist_at(u8 i) {
    u8 *f = i < 2 ? SCRATCH_GOLEM : sun_state + SS_FIST2;
    return (i & 1) ? f + GH_FIST_BYTES : f;
}

// Two of golem_fists.c's, here for the room.
u8 golem_fists_moving(void) BANKED {
    u8 k, n = 0;
    for (k = 0; k < sg_fists; ++k)
        if ((fist_at(k)[GH_FS] & 0x7F) != GH_REST) ++n;
    return n;
}

void golem_fists_tremble(u8 low) BANKED {
    u8 k;
    for (k = 0; k < sg_fists; ++k)
        fist_at(k)[GH_FH] = (u8)((k < 2 ? SG_FIST_RISE : SG_FIST_RISE_2) - low);
}

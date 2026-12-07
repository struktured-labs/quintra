#pragma bank 255
// Tear-free shadow OAM builds (#322 sprite audit).
//
// On a lag frame VBlank OAM DMA can land partway through a frame's OAM build
// and show a torn metasprite: half a 32x32 basilisk flipped, or two poses or
// palettes at once. The draw pass is bracketed by these two calls so DMA is
// held off while it writes. A skipped DMA re-shows the previous whole frame.
// It never skips twice in a row: a loop that overruns by a steady sliver could
// otherwise park VBlank inside the window and freeze sprites for many frames.
#include <gb/gb.h>
#include "core/types.h"
#include "game/loop.h"
#include "game/oam_guard.h"

static u8 oam_guard_epoch;
static u8 oam_guard_skipped;

void oam_guard_begin(void) BANKED {
    oam_guard_epoch = g_vbl_epoch;
    if (!oam_guard_skipped) DISABLE_OAM_DMA;
}

void oam_guard_end(void) BANKED {
    oam_guard_skipped = (u8)(!oam_guard_skipped && g_vbl_epoch != oam_guard_epoch);
    ENABLE_OAM_DMA;
}

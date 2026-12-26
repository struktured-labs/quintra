#pragma bank 36
// Banks 1-34 are full or nearly so; new files live in bank 32 and up.
//
// #740: compound HUD notice words have no room for a space in the six-cell
// notice field, so their two halves take different colours: FREE|MP,
// HP|FULL, MP|FULL, NO|HEAL. Bank 14 (hud_notice.c) sits on its floor.
#include <gb/gb.h>
#include <gb/cgb.h>

#include "core/types.h"
#include "render/hud.h"
#include "render/palette.h"

static const u16 tone_gold[4] = {
    BGR555(0, 0, 0), BGR555(12, 8, 2), BGR555(24, 15, 3), BGR555(31, 25, 8)
};

void hud_notice_two_tone(u8 kind, u8 amount, u8 *attrs) BANKED {
    u8 i, split = 2, a = 7, b = 5;
    if (kind == HUD_NOTICE_WORD) {
        if (amount != NW_FREEMP) return;
        split = 4; a = 5; b = 6;            // gold FREE, MP blue
    } else if (kind == (u8)(HUD_TONE_STATUS | HUD_TONE_MPFULL)) {
        a = 6;                              // MP blue, gold FULL
    } else if (kind != (u8)(HUD_TONE_STATUS | HUD_TONE_HPFULL)
            && kind != (u8)(HUD_TONE_STATUS | HUD_TONE_NOHEAL)) {
        return;
    }
    // NOHEAL keeps the violet already in slot 5; the others want gold there.
    if (kind != (u8)(HUD_TONE_STATUS | HUD_TONE_NOHEAL)
            && !(hud_lent & HUD_LENT_WILL))
        palette_bg_load(5, tone_gold);
    for (i = 0; i < 6; ++i) attrs[i] = (i < split) ? a : b;
}

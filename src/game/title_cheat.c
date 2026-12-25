#pragma bank 33
// Moved from bank 12 (title) to make room for the attract idle timer.
// The two ways into the hidden stage select, the Rift Index (rift_index.c). Input stays
// in title.c so an idle title never pays a far call merely to track a code.

#include <gb/gb.h>
#include <gbdk/console.h>

#include "audio/sfx.h"
#include "core/types.h"
#include "game/title.h"
#include "render/text.h"

static u8 code_pos;

// Trace a crooked loop in both directions before sealing it with B, A. It is
// a Quintra-specific "rift spiral", memorable without borrowing another
// game's famous sequence or appearing during ordinary menu use.
static const u8 code[10] = {
    J_UP, J_RIGHT, J_DOWN, J_LEFT, J_RIGHT,
    J_UP, J_LEFT, J_DOWN, J_B, J_A,
};

void title_cheat_reset(void) BANKED {
    code_pos = 0;
}

u8 title_cheat_code_input(u8 key) BANKED {
    if (key == code[code_pos]) code_pos++;
    else code_pos = (key == J_UP) ? 1 : 0;
    if (code_pos < (u8)sizeof(code)) return 0;
    code_pos = 0;
    return 1;
}

// The rift-spiral code ends in B, A: Boss Rush's title B must not steal it.
u8 title_cheat_expects_b(void) BANKED {
    return (code_pos == 8u) ? 1 : 0;
}

// START held on the title (#1750). A tick a second, and a line from the first
// one on, say the button is alive. The line needs no clearing: letting go
// starts a run, and every other way off the main title redraws the page.
u8 title_start_held(u16 frames) BANKED {
    if (frames >= 300u) return 1;
    if (frames == 60u) {
        gotoxy(4, 14); text_write("KEEP HOLDING");
    } else if (frames != 120u && frames != 180u && frames != 240u) return 0;
    sfx_play_cue(SFX_CUE_CURSOR);
    return 0;
}

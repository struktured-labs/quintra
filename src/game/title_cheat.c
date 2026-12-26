#pragma bank 33
// Moved from bank 12 (title) to make room for the attract idle timer.
// The two ways into the hidden stage select, the Rift Index (rift_index.c). Input stays
// in title.c so an idle title never pays a far call merely to track a code.

#include <gb/gb.h>
#include <gbdk/console.h>

#include "audio/sfx.h"
#include "core/types.h"
#include "game/loop.h"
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
    title_hold = 0;
}

u8 title_cheat_code_input(u8 key) BANKED {
    if (key == code[code_pos]) code_pos++;
    else code_pos = (key == J_UP) ? 1 : 0;
    if (code_pos < (u8)sizeof(code)) return 0;
    code_pos = 0;
    return 1;
}

// UP and B held together for two seconds (#1817; it was START for five, which
// makes a Bluetooth pad pair or switch off). B alone is Boss Rush, and nobody
// presses two buttons in one frame, so a B waits up to B_GRACE frames for its
// UP. Letting B go starts Boss Rush at once: a tap loses nothing.
//
// title.c calls this on a B press and while title_hold is set. The count is
// VBlanks, so a pass that runs long does not make the two seconds longer.
#define B_GRACE   8u
#define HOLD_ALL  120u          // frames with both down
#define HOLD_TICK 30u            // the words and the first tick, then each tick
#define BOTH      (J_UP | J_B)

u8 title_hold;                   // 0 none, 1 B waits for UP, 2 both are down
static u8 since, next_tick;

static void words(const char *text) { gotoxy(4, 14); text_write(text); }

u8 title_rift_hold(u8 keys, u8 pressed) BANKED {
    u8 t = (u8)(g_vbl_epoch - since);
    if (!title_hold) {
        // The spiral code's own B, unless UP says otherwise.
        if (!(pressed & J_B) || (code_pos == 8u && !(keys & J_UP))) return TITLE_HOLD_NONE;
        title_hold = 1;
        since = g_vbl_epoch;
        t = 0;
    }
    if (title_hold == 1u) {
        if (!(keys & J_B) || (!(keys & J_UP) && t >= B_GRACE)) {
            title_hold = 0;
            return TITLE_HOLD_RUSH;
        }
        if (keys & J_UP) {
            title_hold = 2;
            since = g_vbl_epoch;
            next_tick = HOLD_TICK;
        }
        return TITLE_HOLD_BUSY;
    }
    if ((keys & BOTH) != BOTH) {
        // Dropped: the plain title, with nothing of the code entered.
        if (next_tick != HOLD_TICK) words("            ");
        title_cheat_reset();
        return TITLE_HOLD_BUSY;
    }
    if (t >= HOLD_ALL - 1u) {        // t is 0 on the first of them
        title_cheat_reset();
        return TITLE_HOLD_OPEN;
    }
    if (t >= next_tick) {
        if (next_tick == HOLD_TICK) words("KEEP HOLDING");
        next_tick = (u8)(next_tick + HOLD_TICK);
        sfx_play_cue(SFX_CUE_CURSOR);
    }
    return TITLE_HOLD_BUSY;
}

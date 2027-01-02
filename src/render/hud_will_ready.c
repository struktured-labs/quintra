#pragma bank 62

// The end of the MAX recast lock on the Will lane (#2060). While the lock
// is live A is an ordinary attack, and hud_will.c shows the padlock over the
// dim trough with no "A MAX". When the lock ends with a tier stored, the
// ready cue is the digit's blink and a short rising ting. It is not the bank
// arpeggio: nothing was banked, the stored tier only came free.

#include <gb/gb.h>

#include "audio/sfx.h"
#include "core/types.h"
#include "render/hud.h"

// One note on CH1 (nr10 the slide, freq the start pitch), in the form
// test_sound_slides.py reads: an upward slide must not pass 2047 on its
// first step, or the chip mutes the channel as it starts.
static void ting(u8 nr10, u16 freq) {
    if (sfx_melody_locked()) return;
    sfx_will_active = 0;
    sfx_claim_channels(16, 0);
    NR10_REG = nr10;
    NR11_REG = 0x80;       // 50% duty
    NR12_REG = 0xA2;       // loud, fading over ~16 frames
    NR13_REG = (u8)(freq & 0xFF);
    NR14_REG = (u8)(0x80 | (freq >> 8));
}

void hud_will_ready_ting(void) BANKED {
    ting(0x15, 1899);     // a high note sweeping up, a step every 7.8 ms
}

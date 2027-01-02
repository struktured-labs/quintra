#pragma bank 62

// The end of the MAX recast lock on the Will lane (#2060). While the lock
// is live A is an ordinary attack, and hud_will.c shows the padlock over the
// dim trough with no "A MAX". When the lock ends with a tier stored, the
// ready cue is the digit's blink and a short rising ting. It is not the bank
// arpeggio: nothing was banked, the stored tier only came free.

#include <gb/gb.h>

#include "audio/sfx.h"
#include "core/types.h"
#include "game/player.h"
#include "render/hud.h"

static u8 was_locked;      // the lock as the lane last saw it

// One ting on CH1: a high note that sweeps up as it fades.
static void ready_ting(void) {
    if (sfx_melody_locked()) return;
    sfx_will_active = 0;
    sfx_claim_channels(16, 0);
    NR10_REG = 0x15;       // sweep up, a step every 7.8 ms, shift 5
    NR11_REG = 0x80;       // 50% duty
    NR12_REG = 0xA2;       // loud, fading over ~16 frames
    NR13_REG = (u8)(1899 & 0xFF);
    NR14_REG = (u8)(0x80 | (1899 >> 8));
}

u8 hud_will_lock_ended(u8 locked) BANKED {
    if (locked) {
        was_locked = 1;
        return 0;
    }
    if (!was_locked) return 0;
    was_locked = 0;
    if (!player.will_level) return 0;
    ready_ting();
    return 1;
}

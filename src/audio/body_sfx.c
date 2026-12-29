#pragma bank 73   /* roomy (#1998) */
// A boss's body hits the hero (#1998): heavier than any shot. A low burst of
// 15-bit noise, two frames later a burst of grittier 7-bit noise, and over them
// a sting that falls from D5 (587 Hz) to about 130 Hz in a tenth of a second.
// It replaces the ordinary hurt sound for that hit only.
//
// It gives way: channel 1 to the low-health blip, the hero's own Will and
// power-up figures, a fanfare and anything that claimed it for longer; the
// noise channel never to a beat of the low-health heartbeat, and while the
// heartbeat plays it claims nothing, so no beat waits behind it. Short claims:
// the drums are back within a sixth of a second.
#include <gb/gb.h>

#include "audio/music.h"
#include "audio/music_fx.h"
#include "audio/sfx.h"
#include "core/types.h"

#define BODY_GRIT_AT  2          // frames from the burst to the grit
#define BODY_CH1      14         // frames the sting keeps channel 1
#define BODY_CH4      10         // frames the noise keeps channel 4

static u8 body_t;

static void tone(u8 nr10, u8 nr11, u8 nr12, u16 freq) {
    sfx_claim_channels(BODY_CH1, 0);
    NR10_REG = nr10;
    NR11_REG = nr11;
    NR12_REG = nr12;
    NR13_REG = (u8)(freq & 0xFF);
    NR14_REG = (u8)(0x80 | (freq >> 8));
}

// A heartbeat beat is the drums' only piece with envelope period 2 (heart_play).
static u8 beat_sounding(void) {
    return music_drum_hold && (NR42_REG & 7) == 2;
}

static void noise(u8 env, u8 poly) {
    if (music_layers & MUSIC_LAYER_HEART) {
        if (beat_sounding()) return;
    } else {
        sfx_claim_channels(0, BODY_CH4);
    }
    NR41_REG = 0;
    NR42_REG = env;
    NR43_REG = poly;
    NR44_REG = 0x80;
}

void sfx_boss_body(void) BANKED {
    u8 ch1 = 1;
    if (sfx_melody_locked() || sfx_will_active || sfx_ch1_busy > 8) ch1 = 0;
    // The blip: a short claim of its own, kept.
    else if (sfx_ch1_busy && NR12_REG == 0x62) ch1 = 0;
    noise(0xF2, 0x55);
    if (!ch1) return;
    tone(0x2B, 0x80, 0xF3, 1825);        // D5, falling: sweep 2/128 s, f/8 a step
    // The grit comes on the Will figure's per-frame slot (sfx_will.c).
    body_t = 0;
    sfx_will_active = SFX_ACTIVE_BODY;
}

void sfx_tick_body(void) BANKED {
    if (++body_t < BODY_GRIT_AT) return;
    sfx_will_active = 0;
    noise(0xE3, 0x4D);
}

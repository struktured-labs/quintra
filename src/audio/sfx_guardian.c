#pragma bank 73   /* roomy; the dispatcher's bank is full */
// The stone guardians' voices (#1977, #1978). They used the general SFX_TICK,
// SFX_FIRE and SFX_HIT, which every shot and hit in the room also makes.
//
//   Glarestone locks on: a bright chirp rising to nothing, ~30 ms.
//   It fires:            an electric buzz (7-bit noise) under a fast falling
//                        zap, as long as the beam burns.
//   Cragmortar lobs:     a bell falling about a third while the ball flies
//                        (LOBBER_FLY_FRAMES), fading as it comes down.
//   The ball lands:      a long low boom of noise over a dropping thump.
//
// The CH4 halves always play; the CH1 halves give way to a fanfare
// (sfx_melody_locked), and every claim ends, so the music gets both back.

#include <gb/gb.h>
#include "audio/sfx.h"
#include "core/types.h"

static void ch1(u8 nr10, u8 nr11, u8 nr12, u16 x, u8 frames) {
    if (sfx_melody_locked()) return;
    NR10_REG = nr10;
    NR11_REG = nr11;
    NR12_REG = nr12;
    NR13_REG = (u8)(x & 0xFF);
    NR14_REG = (u8)(0x80 | (x >> 8));
    sfx_claim_channels(frames, 0);
}

static void ch4(u8 nr42, u8 nr43, u8 frames) {
    NR42_REG = nr42;
    NR43_REG = nr43;
    NR44_REG = 0x80;
    sfx_claim_channels(0, frames);
}

void sfx_guardian_lock(void) BANKED {
    sfx_will_active = 0;
    // Duty 12.5%, ~810 Hz, sweep up every 1/128 s by a 32nd: four steps to
    // ~3 kHz, then the sweep overflows and the channel stops by itself.
    ch1(0x15, 0x00, 0xB1, 1887u, 6);
}

void sfx_guardian_zap(void) BANKED {
    sfx_will_active = 0;
    // CH4: 7-bit noise at a buzzing clock, 13 falling every 2/64 s: ~400 ms,
    // the beam's 16 frames and its fade.
    ch4(0xD2, 0x4A, SENTRY_ZAP_FRAMES);
    // CH1: duty 12.5%, ~2.7 kHz falling fast: the zap's leading edge.
    ch1(0x1C, 0x00, 0xF2, 2000u, 14);
}

void sfx_guardian_lob(void) BANKED {
    sfx_will_active = 0;
    // Duty 25%, ~1.2 kHz, down a 128th every 6/128 s: about 500 Hz lower by
    // the landing. 15 falling every 4/64 s, a struck bell's long tail.
    ch1(0x6F, 0x40, 0xF4, 1939u, SENTRY_BELL_FRAMES);
}

void sfx_guardian_boom(void) BANKED {
    sfx_will_active = 0;
    // CH4: 15-bit noise at a low clock, 15 falling every 3/64 s: ~700 ms.
    ch4(0xF3, 0x74, SENTRY_BOOM_FRAMES);
    // CH1: duty 50%, ~150 Hz dropping: the weight under it.
    ch1(0x2A, 0x80, 0xF2, 1174u, 12);
}

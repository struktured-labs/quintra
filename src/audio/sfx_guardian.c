#pragma bank 73   /* roomy; the dispatcher's bank is full */
// The stone guardians' voices (#1977, #1978). They used the general SFX_TICK,
// SFX_FIRE and SFX_HIT, which every shot and hit in the room also makes.
//
//   Glarestone locks on: a bright chirp rising until the sweep runs out,
//                        ~16 ms.
//   It fires:            an electric buzz (7-bit noise) under a fast falling
//                        zap, as long as the beam burns.
//   Cragmortar lobs:     a bell falling about a third while the ball flies
//                        (LOBBER_FLY_FRAMES), fading as it comes down.
//   The ball lands:      a long low boom of noise over a falling thump, high
//                        enough for a small speaker (#1985 review: at 150 Hz it
//                        all but vanished on stage 6).
//
// They give way, as a boss's floor attack does (floor_sfx.c):
//   CH1  to a fanfare, a Will chime (playing or waiting), the hurt sound and
//        the low-health blip, and to a bell still ringing from either
//        guardian. Only the boom's thump may end a bell: its ball has landed.
//   CH4  always sounds, but with the low-health heartbeat playing it claims
//        nothing, so the music never skips a beat for it.
// Every claim ends, so the music gets both channels back.

#include <gb/gb.h>
#include "audio/music.h"
#include "audio/sfx.h"
#include "core/types.h"

static u8 bell_at;        // sys_time the last bell began; rings SENTRY_BELL_FRAMES

static u8 bell_ringing(void) {
    return sfx_ch1_busy && (u8)((u8)sys_time - bell_at) < SENTRY_BELL_FRAMES;
}

static u8 ch1_taken(void) {
    return sfx_will_active || sfx_will_pending || sfx_melody_locked()
        || (sfx_ch1_busy && (sfx_ch1_cue == SFX_HURT || sfx_ch1_cue == SFX_LOWHP));
}

static void ch1(u8 nr10, u8 nr11, u8 nr12, u16 freq, u8 frames) {
    NR10_REG = nr10;
    NR11_REG = nr11;
    NR12_REG = nr12;
    NR13_REG = (u8)(freq & 0xFF);
    NR14_REG = (u8)(0x80 | (freq >> 8));
    sfx_claim_channels(frames, 0);
    sfx_ch1_cue = SFX_GUARDIAN;
}

static void ch4(u8 nr42, u8 nr43, u8 frames) {
    NR42_REG = nr42;
    NR43_REG = nr43;
    NR44_REG = 0x80;
    if (!(music_layers & MUSIC_LAYER_HEART)) sfx_claim_channels(0, frames);
}

void sfx_guardian_lock(void) BANKED {
    if (ch1_taken() || bell_ringing()) return;
    // Duty 12.5%, ~1.0 kHz, sweep up every 1/128 s by a 32nd: one step to
    // ~1.3 kHz, then the sweep overflows and the channel stops by itself.
    ch1(0x15, 0x00, 0xB1, 1887u, 6);
}

void sfx_guardian_zap(void) BANKED {
    // CH4: 7-bit noise at a buzzing clock, 13 falling every 2/64 s: ~400 ms,
    // the beam's 16 frames and its fade.
    ch4(0xD2, 0x4A, SENTRY_ZAP_FRAMES);
    if (ch1_taken() || bell_ringing()) return;
    // CH1: duty 12.5%, ~2.1 kHz falling fast: the zap's leading edge.
    ch1(0x1C, 0x00, 0xF2, 2000u, 14);
}

void sfx_guardian_lob(void) BANKED {
    if (ch1_taken() || bell_ringing()) return;
    // Duty 25%, ~1.2 kHz, down a 128th every 6/128 s: about 500 Hz lower by
    // the landing. 15 falling every 4/64 s, a struck bell's long tail.
    ch1(0x6F, 0x40, 0xF4, 1939u, SENTRY_BELL_FRAMES);
    bell_at = (u8)sys_time;
}

void sfx_guardian_boom(void) BANKED {
    // CH4: 15-bit noise at a low clock, 15 falling every 3/64 s: ~700 ms.
    ch4(0xF3, 0x64, SENTRY_BOOM_FRAMES);
    if (ch1_taken()) return;
    // CH1: duty 50%, ~440 Hz falling: the weight under it, where a small
    // speaker still plays it.
    ch1(0x2A, 0x80, 0xF2, 1750u, 12);
    bell_at = (u8)(sys_time - SENTRY_BELL_FRAMES);   // the bell is over
}

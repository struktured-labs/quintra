#pragma bank 55   /* pinned: banks 1-31 are full (CLAUDE.md) */
// #1657: a hit on a Colossus and a shot its armour turns must never sound
// alike. Carmelo, on Harkstone: "its really hard to tell if the hit lands
// we need to make it painfully obvious whether its ineffective or not".
//
//   armour: a high, thin metallic ting falling fast over a bright 7-bit
//           noise rattle: a ricochet. No hurt flash, no hit-stop, the bar
//           stays still (the callers).
//   hit:    a low thump dropping in pitch under a long, heavy noise crunch:
//           an impact. The boss bar jolts (boss_bar_jolt_start); on
//           Harkstone the body also flashes longer and the world stops a
//           second beat (combat_shot_hit.c).
//
// Banked, as the rune and Tone Path voices are, so the resident dispatcher
// (sfx.c) and its enum stay as they are.

#include <gb/gb.h>
#include "audio/sfx.h"
#include "core/types.h"

// CH1 is the melody's. A volley held on the stone clanks or lands several
// times a second, so the CH1 half of each sound plays at most once per
// CH1_EVERY frames and claims CH1 for CH1_CLAIM (#1657 review: one per 12,
// claiming 10, held the melody off CH1 most of the fight). A melody lock
// (a fanfare, cue_sfx.c) keeps CH1 outright. The CH4 half plays every time.
#define CH1_EVERY 24u
#define CH1_CLAIM 6

static u8 ting_at, thump_at;

static u8 ch1_free(u8 *at) {
    u8 now = (u8)sys_time;
    if (sfx_melody_locked() || (u8)(now - *at) < CH1_EVERY) return 0;
    *at = now;
    return 1;
}

void sfx_play_armour(void) BANKED {
    sfx_will_active = 0;
    // CH4: 7-bit (metallic) noise, fast clock; envelope 9 falling every
    // 1/64 s: ~140 ms, inside the 8-frame claim.
    NR42_REG = 0x91;
    NR43_REG = 0x19;
    NR44_REG = 0x80;
    sfx_claim_channels(0, 8);
    if (ch1_free(&ting_at)) {
        // CH1: duty 25%, ~2.08 kHz, sweep down fast (time 1, decrease,
        // shift 2), envelope 12 falling every 1/64 s: a ting of ~190 ms.
        NR10_REG = 0x1A;
        NR11_REG = 0x40;
        NR12_REG = 0xC1;
        NR13_REG = (u8)(1985u & 0xFF);
        NR14_REG = (u8)(0x80 | (1985u >> 8));
        sfx_claim_channels(CH1_CLAIM, 0);
    }
}

// Two blades meet (#1915): a hard metallic edge and a clear high ring that
// lasts, over whatever CH1 plays.
void sfx_play_clang(void) BANKED {
    sfx_will_active = 0;
    NR42_REG = 0xF2;                 // 7-bit noise, 30 ms a step: ~470 ms
    NR43_REG = 0x2A;
    NR44_REG = 0x80;
    NR10_REG = 0;                    // no sweep: it rings
    NR11_REG = 0x40;                 // 25% duty, ~2.7 kHz
    NR12_REG = 0xF3;
    NR13_REG = (u8)(2000u & 0xFF);
    NR14_REG = (u8)(0x80 | (2000u >> 8));
    sfx_claim_channels(30, 18);
}

void sfx_play_boss_hit(void) BANKED {
    sfx_will_active = 0;
    // CH4: 15-bit noise, low clock (~1.4 kHz), full volume falling every
    // 1/64 s: a ~230 ms crunch, inside the 14-frame claim; heavier and
    // longer than SFX_HIT's dry one.
    NR42_REG = 0xF1;
    NR43_REG = 0x63;
    NR44_REG = 0x80;
    sfx_claim_channels(0, 14);
    if (ch1_free(&thump_at)) {
        // CH1: duty 50%, ~290 Hz swept down, full volume falling every
        // 1/64 s: a thump under the crunch.
        NR10_REG = 0x1A;
        NR11_REG = 0x80;
        NR12_REG = 0xF1;
        NR13_REG = (u8)(1600u & 0xFF);
        NR14_REG = (u8)(0x80 | (1600u >> 8));
        sfx_claim_channels(CH1_CLAIM, 0);
    }
}

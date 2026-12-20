#pragma bank 55   /* pinned: banks 1-31 are full (CLAUDE.md) */
// #1657: a hit on a Colossus and a shot its armour turns must never sound
// alike. Carmelo, on Harkstone: "its really hard to tell if the hit lands
// we need to make it painfully obvious whether its ineffective or not".
//
//   armour: a high, thin metallic ting falling fast over a bright 7-bit
//           noise rattle: a ricochet. No hurt flash, no hit-stop, the bar
//           stays still (the callers).
//   hit:    a low thump dropping in pitch under a long, heavy noise crunch:
//           an impact. The body flashes white, the world stops a beat and
//           the boss bar jolts (boss_bar_jolt_start).
//
// Banked, as the rune and Tone Path voices are, so the resident dispatcher
// (sfx.c) and its enum stay as they are.

#include <gb/gb.h>
#include "audio/sfx.h"
#include "core/types.h"
#include "game/boss_bar.h"

u8 boss_bar_y = BOSS_BAR_OAM_Y;
static u8 jolt;

static u8 ting_at;

void sfx_play_armour(void) BANKED {
    u8 now = (u8)sys_time;
    sfx_will_active = 0;
    // CH4: 7-bit (metallic) noise, fast clock, short: every clank.
    NR42_REG = 0x91;
    NR43_REG = 0x19;
    NR44_REG = 0x80;
    // CH1: duty 25%, ~2.1 kHz, sweep down fast (time 1, decrease, shift 2),
    // envelope 12 falling every step: a ting gone in ~10 frames. At most
    // one per 12 frames: a volley held on the shut stone clanks several
    // times a second, and CH1 is the melody's.
    if ((u8)(now - ting_at) >= 12u) {
        ting_at = now;
        NR10_REG = 0x1A;
        NR11_REG = 0x40;
        NR12_REG = 0xC1;
        NR13_REG = (u8)(1985u & 0xFF);
        NR14_REG = (u8)(0x80 | (1985u >> 8));
        sfx_claim_channels(10, 8);
    } else {
        sfx_claim_channels(0, 8);
    }
}

static u8 thump_at;

void sfx_play_boss_hit(void) BANKED {
    u8 now = (u8)sys_time;
    sfx_will_active = 0;
    // CH4: 15-bit noise, low clock, loud and slow to fall (~150 ms):
    // heavier and longer than SFX_HIT's dry 70 ms crunch. Every hit.
    NR42_REG = 0xF3;
    NR43_REG = 0x63;
    NR44_REG = 0x80;
    // CH1: duty 50%, ~290 Hz, swept down: a thump under the crunch, at
    // most one per 12 frames (CH1 is the melody's; see the ting).
    if ((u8)(now - thump_at) >= 12u) {
        thump_at = now;
        NR10_REG = 0x1A;
        NR11_REG = 0x80;
        NR12_REG = 0xF2;
        NR13_REG = (u8)(1600u & 0xFF);
        NR14_REG = (u8)(0x80 | (1600u >> 8));
        sfx_claim_channels(12, 14);
    } else {
        sfx_claim_channels(0, 14);
    }
}

// The boss bar jolts down 2 px and back, twice, when a hit lands.
void boss_bar_jolt_start(void) BANKED {
    jolt = 8;
}

void boss_bar_jolt_tick(void) BANKED {
    if (jolt) --jolt;
    boss_bar_y = (u8)(BOSS_BAR_OAM_Y + ((jolt & 2) ? 2 : 0));
}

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

void sfx_play_armour(void) BANKED {
    sfx_will_active = 0;
    // CH1: duty 25%, ~2.1 kHz, sweep down fast (time 1, decrease, shift 2),
    // envelope 12 falling every step: a ting that is gone in ~10 frames.
    NR10_REG = 0x1A;
    NR11_REG = 0x40;
    NR12_REG = 0xC1;
    NR13_REG = (u8)(1985u & 0xFF);
    NR14_REG = (u8)(0x80 | (1985u >> 8));
    // CH4: 7-bit (metallic) noise, fast clock, short.
    NR42_REG = 0x91;
    NR43_REG = 0x19;
    NR44_REG = 0x80;
    sfx_claim_channels(10, 8);
}

void sfx_play_boss_hit(void) BANKED {
    sfx_will_active = 0;
    // CH1: duty 50%, ~290 Hz, swept down: a thump under the crunch.
    NR10_REG = 0x1A;
    NR11_REG = 0x80;
    NR12_REG = 0xF2;
    NR13_REG = (u8)(1600u & 0xFF);
    NR14_REG = (u8)(0x80 | (1600u >> 8));
    // CH4: 15-bit noise, low clock, loud and slow to fall (~150 ms):
    // heavier and longer than SFX_HIT's dry 70 ms crunch.
    NR42_REG = 0xF3;
    NR43_REG = 0x63;
    NR44_REG = 0x80;
    sfx_claim_channels(12, 14);
}

// The boss bar jolts down 2 px and back, twice, when a hit lands.
void boss_bar_jolt_start(void) BANKED {
    jolt = 8;
}

void boss_bar_jolt_tick(void) BANKED {
    if (jolt) --jolt;
    boss_bar_y = (u8)(BOSS_BAR_OAM_Y + ((jolt & 2) ? 2 : 0));
}

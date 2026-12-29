#pragma bank 34   /* pinned: banks 1-31 are full (CLAUDE.md) */
// The two Will figures: the mastery cap-up and the tier bank (#1740). Both
// run from sfx_tick through sfx_tick_will while sfx_will_active is set.

#include <gb/gb.h>

#include "audio/sfx.h"
#include "core/types.h"
#include "game/player.h"
#include "game/will.h"

// The mastery cap-up is a power-up, not a pickup. CH1 only. A sweep climbs from
// C4 to A4 while the volume swells from 4 toward 10, then a C5 rings. It used to
// sweep past 1.8 kHz to a thin G6 (#1901). Peak volume stays under a shot (12).
// Nothing here writes the music lead or the noise channel, and nothing locks the
// effect bus. The whole gesture is about 0.45s, with none of the coin's B5-E6 pair.
#define WILL_NOTES 2
#define WILL_CLAIM 34
// Rows 2 and 3 are the magic pickup's (sfx_play_magic): A4, then E5 ringing.
#define MAGIC_STEP 2
#define MAGIC_CLAIM 21
static const u8 will_gap[WILL_NOTES + 2] = { 20, 0, 5, 0 };
static const u8 will_sweep[WILL_NOTES + 2] = { 0x56, 0x00, 0x00, 0x00 };
static const u8 will_duty[WILL_NOTES + 2] = { 0x80, 0x80, 0x80, 0x80 };
static const u8 will_env[WILL_NOTES + 2] = { 0x4C, 0xA3, 0xB2, 0xD3 };
static const u16 will_freq[WILL_NOTES + 2] = { 1547, 1798, 1750, 1849 };

static u8 will_step;
static u8 will_timer;

static void will_emit(u8 step) {
    NR10_REG = will_sweep[step];
    NR11_REG = will_duty[step];
    NR12_REG = will_env[step];
    NR13_REG = (u8)(will_freq[step] & 0xFF);
    NR14_REG = (u8)(0x80 | (will_freq[step] >> 8));
}

// A banked Will tier (#1740). It was four quick notes from A5 up to C#8,
// 4.4 kHz at close to a shot's volume; players called it shrill (#1901). Now it
// is low and soft: 50% duty, no note above E5 (659 Hz), and each note swells
// in instead of striking. The last one rings. A tier starts higher than the one
// before, and the tier that fills the gauge says more. CH1 only, no sweep, never
// above a shot's volume (12); the claim ends with the ring, so the music takes
// CH1 back on its next note with nothing left set.
//
// WILL_CUE picks the figure:
//   1 Swell  two warm notes a fifth or so apart; the full gauge climbs four
//   2 Glow   one long low note; the full gauge answers it a fifth up
//   3 Climb  the old figure's quick rise, two octaves and more lower
#ifndef WILL_CUE
#define WILL_CUE 1
#endif
#define BANK_ROW 6                    // notes of a tier, 0 ends it
#if WILL_CUE == 1
#define BANK_GAP   5                  // frames a note swells
#define BANK_SWELL 0x79               // volume 7 up one a 1/64 s
#define BANK_RING  0xB3
#define BANK_CLAIM 30                 // frames of the ring
static const u16 bank_freq[4 * BANK_ROW] = {
    1452, 1650, 0, 0, 0, 0,   // A3 E4
    1575, 1750, 0, 0, 0, 0,   // C#4 A4
    1650, 1783, 0, 0, 0, 0,   // E4 B4
    1452, 1650, 1750, 1849, 0, 0,   // A3 E4 A4 E5
};
#elif WILL_CUE == 2
#define BANK_GAP   9
#define BANK_SWELL 0x39
#define BANK_RING  0xB4
#define BANK_CLAIM 36
static const u16 bank_freq[4 * BANK_ROW] = {
    1379, 0, 0, 0, 0, 0,   // G3
    1517, 0, 0, 0, 0, 0,   // B3
    1602, 0, 0, 0, 0, 0,   // D4
    1714, 1825, 0, 0, 0, 0,   // G4 D5
};
#else
#define BANK_GAP   3
#define BANK_SWELL 0x89
#define BANK_RING  0xB3
#define BANK_CLAIM 30
static const u16 bank_freq[4 * BANK_ROW] = {
    1452, 1575, 1650, 0, 0, 0,   // A3 C#4 E4
    1575, 1650, 1750, 0, 0, 0,   // C#4 E4 A4
    1650, 1750, 1783, 0, 0, 0,   // E4 A4 B4
    1650, 1750, 1783, 1812, 1849, 0,   // E4 A4 B4 C#5 E5
};
#endif
static u8 bank_at;           // the note playing, in bank_freq
static u8 bank_on;           // 0: the figure is the cap-up's
static u8 bank_owed;         // a fanfare held the bank's chime back

static void bank_emit(u8 env) {
    u16 f = bank_freq[bank_at];
    NR10_REG = 0;
    NR11_REG = 0x80;
    NR12_REG = env;
    NR13_REG = (u8)(f & 0xFF);
    NR14_REG = (u8)(0x80 | (f >> 8));
    will_timer = BANK_GAP;
    sfx_claim_channels(BANK_GAP + 4, 0);
}

// The note has swelled: the next one, or the last again to ring.
static void bank_next(void) {
    if (bank_freq[(u8)(bank_at + 1)]) {
        ++bank_at;
        bank_emit(BANK_SWELL);
        return;
    }
    bank_emit(BANK_RING);
    sfx_claim_channels(BANK_CLAIM, 0);
    bank_on = 0;
    sfx_will_active = 0;
}

void sfx_play_will_bank(void) BANKED {
    u8 tier = player.will_level;
    if (sfx_melody_locked()) {
        bank_owed = 1;
        sfx_will_pending = 1;
        return;
    }
    bank_owed = 0;
    // Spent while the fanfare held it back.
    if (!tier) return;
    if (pend_kind != SFX_PEND_DEATH_BUMP) pend_kind = 0;
    sfx_will_active = 1;
    bank_on = 1;
    // The tier that fills the gauge plays the full figure, whatever the cap.
    if (tier >= WILL_LEVEL_CAP) tier = 4;
    bank_at = (u8)((u8)(tier - 1) * BANK_ROW);
    bank_emit(BANK_SWELL);
}

void sfx_play_will(void) BANKED {
    if (bank_owed) {
        sfx_play_will_bank();
        return;
    }
    bank_on = 0;
    sfx_will_active = 1;
    will_step = 0;
    will_timer = will_gap[0];
    sfx_claim_channels(WILL_CLAIM, 0);
    will_emit(0);
}

// Magic picked up, a well, a cure. Plain notes: this was one slide up from
// 898 Hz whose first step passed the chip's top, which switches the channel
// off, so it never made a sound. A slide that starts lower runs away upwards
// past 3 kHz instead, too shrill (#1901).
void sfx_play_magic(void) BANKED {
    if (pend_kind != SFX_PEND_DEATH_BUMP) pend_kind = 0;
    bank_on = 0;
    sfx_will_active = 1;
    will_step = MAGIC_STEP;
    will_timer = will_gap[MAGIC_STEP];
    sfx_claim_channels(MAGIC_CLAIM, 0);
    will_emit(MAGIC_STEP);
}

void sfx_tick_will(void) BANKED {
    u8 next;
    if (sfx_will_active == SFX_ACTIVE_BODY) {
        sfx_tick_body();
        return;
    }
    if (sfx_will_active == SFX_ACTIVE_POWERUP) {
        sfx_tick_powerup();
        return;
    }
    if (--will_timer) return;
    if (bank_on) {
        bank_next();
        return;
    }
    next = (u8)(will_step + 1);
    will_step = next;
    will_emit(next);
    if ((u8)(next + 1) >= WILL_NOTES) {
        sfx_will_active = 0;
        return;
    }
    will_timer = will_gap[next];
}

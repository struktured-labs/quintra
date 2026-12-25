#pragma bank 34   /* pinned: banks 1-31 are full (CLAUDE.md) */
// The two Will figures: the mastery cap-up and the tier bank (#1740). Both
// run from sfx_tick through sfx_tick_will while sfx_will_active is set.

#include <gb/gb.h>

#include "audio/sfx.h"
#include "core/types.h"
#include "game/player.h"
#include "game/will.h"

// The mastery cap-up is a power-up, not a pickup. CH1 only. A sweep climbs from C4
// while the volume swells from 4 toward 10, then a short 25% duty G6 ring
// shimmers at the top. Peak volume stays under a shot (12). Nothing here
// writes the music lead or the noise channel, and nothing locks the effect
// bus. The whole gesture is about 0.45s, with none of the coin's B5-E6 pair.
#define WILL_NOTES 2
#define WILL_CLAIM 34
static const u8 will_gap[WILL_NOTES] = { 20, 0 };
static const u8 will_sweep[WILL_NOTES] = { 0x55, 0x00 };
static const u8 will_duty[WILL_NOTES] = { 0x80, 0x40 };
static const u8 will_env[WILL_NOTES] = { 0x4C, 0xA1 };
static const u16 will_freq[WILL_NOTES] = { 1547, 1964 };

static u8 will_step;
static u8 will_timer;

static void will_emit(u8 step) {
    NR10_REG = will_sweep[step];
    NR11_REG = will_duty[step];
    NR12_REG = will_env[step];
    NR13_REG = (u8)(will_freq[step] & 0xFF);
    NR14_REG = (u8)(0x80 | (will_freq[step] >> 8));
}

// A banked Will tier (#1740): four quick rising notes of A major and a ring on
// the last. Each tier starts a chord tone higher, and the bank that fills the
// gauge adds a fifth note. CH1 only, no sweep, never above a shot's volume
// (12); the claim ends with the ring, so the music takes CH1 back on its next
// note with nothing left set.
#define BANK_GAP   4
#define BANK_CLAIM 40
static const u16 bank_freq[8] = {     // A5 C#6 E6 A6 C#7 E7 A7 C#8
    1899, 1930, 1949, 1974, 1989, 1998, 2011, 2018
};
static u8 bank_note;     // next bank_freq row
static u8 bank_left;     // notes to come; 0: the figure is the cap-up's
static u8 bank_owed;     // a fanfare held the bank's chime back

static void bank_emit(void) {
    u16 f = bank_freq[bank_note++];
    --bank_left;
    NR10_REG = 0;
    NR11_REG = 0x80;
    NR12_REG = bank_left ? 0xB2 : 0xC4;
    NR13_REG = (u8)(f & 0xFF);
    NR14_REG = (u8)(0x80 | (f >> 8));
    will_timer = BANK_GAP;
    if (!bank_left) sfx_will_active = 0;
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
    if (tier > 4) tier = 4;
    if (pend_kind != SFX_PEND_DEATH_BUMP) pend_kind = 0;
    sfx_will_active = 1;
    bank_note = (u8)(tier - 1);
    bank_left = tier >= WILL_LEVEL_CAP ? 5 : 4;
    sfx_claim_channels(BANK_CLAIM, 0);
    bank_emit();
}

void sfx_play_will(void) BANKED {
    if (bank_owed) {
        sfx_play_will_bank();
        return;
    }
    bank_left = 0;
    sfx_will_active = 1;
    will_step = 0;
    will_timer = will_gap[0];
    sfx_claim_channels(WILL_CLAIM, 0);
    will_emit(0);
}

void sfx_tick_will(void) BANKED {
    u8 next;
    if (sfx_will_active == SFX_ACTIVE_POWERUP) {
        sfx_tick_powerup();
        return;
    }
    if (--will_timer) return;
    if (bank_left) {
        bank_emit();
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

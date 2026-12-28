#pragma bank 68   /* beside floor_sfx.c */
// See guardian_sfx.h. Measured over the songs of stages 3 and 5 to 9 on a small
// speaker (#1977, #1978): every tone is 587 Hz or lower and falls or stays, and
// the bite of the zap and the boom is the noise channel's.
#include <gb/gb.h>

#include "audio/guardian_sfx.h"
#include "audio/music.h"
#include "audio/music_fx.h"
#include "audio/sfx.h"
#include "core/types.h"
#include "game/magic.h"

extern u8 sfx_will_active;
extern u8 ch4_busy_frames;

typedef struct { u8 cue, at, sweep, duty, env; u16 freq; } tone_t;
typedef struct { u8 cue, at, env, poly; } noise_t;

static const tone_t tones[] = {
    // One note struck twice: the eye clicks into place. (Two different notes
    // would be a pickup.)
    { GUARD_LOCK,  0, 0x00, 0x40, 0xC1, 1825 },     // D5
    { GUARD_LOCK,  4, 0x00, 0x40, 0xC1, 1825 },
    // A low buzz, cut in and out.
    { GUARD_ZAP,   0, 0x00, 0x00, 0xF1, 1156 },     // D3
    { GUARD_ZAP,   2, 0x00, 0x00, 0xF1, 1156 },
    { GUARD_ZAP,   4, 0x00, 0x00, 0xF1, 1156 },
    { GUARD_ZAP,   6, 0x00, 0x00, 0xF1, 1156 },
    { GUARD_ZAP,   8, 0x00, 0x00, 0xF1, 1156 },
    { GUARD_ZAP,  10, 0x00, 0x00, 0xF1, 1156 },
    { GUARD_ZAP,  12, 0x00, 0x00, 0xF1, 1156 },
    // The ball falls: C5 A4 G4 E4, a stroke a quarter of its flight...
    { GUARD_BELL,  0, 0x00, 0x80, 0xD3, 1797 },
    { GUARD_BELL,  8, 0x00, 0x80, 0xD3, 1750 },
    { GUARD_BELL, 16, 0x00, 0x80, 0xD3, 1714 },
    { GUARD_BELL, 24, 0x00, 0x80, 0xD3, 1651 },
    // ...and lands on G3, which drops away.
    { GUARD_BOOM,  0, 0x2B, 0x80, 0xF3, 1379 },
};
static const noise_t noises[] = {
    { GUARD_LOCK,  0, 0xA1, 0x34 }, { GUARD_LOCK,  4, 0xA1, 0x34 },
    { GUARD_ZAP,   0, 0xF1, 0x39 }, { GUARD_ZAP,   2, 0xE1, 0x34 },
    { GUARD_ZAP,   4, 0xF1, 0x39 }, { GUARD_ZAP,   6, 0xE1, 0x34 },
    { GUARD_ZAP,   8, 0xF1, 0x39 }, { GUARD_ZAP,  10, 0xE1, 0x34 },
    { GUARD_BOOM,  0, 0xF1, 0x34 }, { GUARD_BOOM,  2, 0xF3, 0x56 },
    { GUARD_BOOM,  8, 0xB3, 0x65 },
};
// Ticks each cue holds the other guardian off.
static const u8 length[4] = { 8, 32, 14, 12 };

static u8 guard_who, guard_cue, guard_room;
static u16 guard_from;           // sys_time when it began

// A shot, a coin or a click gives way (8 frames); anything that holds CH1 for
// longer does not, nor do the low-health blip and the hero's own hurt.
static u8 ch1_kept(void) {
    if (sfx_will_active || sfx_ch1_busy > 8) return 1;
    return sfx_ch1_busy && (NR12_REG == 0x62 || NR12_REG == 0xE1);
}

// While the low-health heartbeat plays, the noise channel is all its own: a beat
// due while a guardian held it would never be played (music_fx.c heart_step).
static u8 ch4_kept(void) {
    return ch4_busy_frames > 8 || (music_layers & MUSIC_LAYER_HEART);
}

// Frames a cue may take: its ticks, and room for hit-stop, which holds the
// guardian's clock but not sys_time.
#define GUARD_SLACK 32u

void guard_sfx(u8 who, u8 cue, u8 t) BANKED {
    u8 i;
    const tone_t *n = tones;
    const noise_t *z = noises;
    if (!t) {
        if (guard_room == magic_room_serial && guard_who != who
            && (u16)(sys_time - guard_from) < (u16)(length[guard_cue] + GUARD_SLACK)
            && cue <= guard_cue) return;
        guard_room = magic_room_serial;
        guard_who = who;
        guard_cue = cue;
        guard_from = sys_time;
    } else if (who != guard_who || cue != guard_cue || guard_room != magic_room_serial
               || (u16)(sys_time - guard_from) > (u16)(t + GUARD_SLACK)) {
        // Not the cue whose start was heard: an attack that began off screen
        // stays silent to its end, rather than playing from the middle.
        return;
    }
    if (sfx_melody_locked()) return;
    for (i = 0; i < sizeof(tones) / sizeof(tones[0]); ++i, ++n) {
        if (n->cue != cue || n->at != t || ch1_kept()) continue;
        sfx_claim_channels(cue == GUARD_BELL ? 8 : cue == GUARD_BOOM ? 14 : 5, 0);
        NR10_REG = n->sweep;
        NR11_REG = n->duty;
        NR12_REG = n->env;
        NR13_REG = (u8)(n->freq & 0xFF);
        NR14_REG = (u8)(0x80 | (n->freq >> 8));
    }
    for (i = 0; i < sizeof(noises) / sizeof(noises[0]); ++i, ++z) {
        if (z->cue != cue || z->at != t || ch4_kept()) continue;
        // Short: the drums and the heartbeat are soon back.
        sfx_claim_channels(0, cue == GUARD_BOOM ? 7 : 4);
        NR41_REG = 0;
        NR42_REG = z->env;
        NR43_REG = z->poly;
        NR44_REG = 0x80;
    }
}

#pragma bank 63   /* pinned: banks 1-31 are full (CLAUDE.md) */
// The studio splash's bass drop (#1762), about a second and a half: a riser
// while the logo fades in, a one-frame gap, the drop on splash frame 16 (full
// brightness), a wobble that speeds up, and a tail. Original; no sample.
//
// It is a function of the splash frame alone, with no state to clear. Music
// is stopped here and no SFX plays, so it owns the four channels until
// splash_sting(0). It never writes NR50..NR52.
#include <gb/gb.h>

#include "audio/music_song.h"
#include "audio/splash_sting.h"
#include "core/types.h"

#define RISER_END  15u    // the gap before the drop
#define DROP       16u

// A saturated sine with its 2nd, 3rd and 5th harmonics: the GBC speaker loses
// a 50 Hz fundamental, and the ear puts it back from these.
static const u8 growl[16] = {
    0xBE, 0xFF, 0xFE, 0xEE, 0xDC, 0xBB, 0xCD, 0xCA,
    0x53, 0x23, 0x44, 0x32, 0x11, 0x10, 0x00, 0x14,
};

// Bass periods: 65536 / f on CH3. The same period on a pulse channel sounds
// an octave up, half of it two octaves up.
enum { N_G1, N_BB1, N_F1, N_D1 };
static const u16 period[4] = { 1337, 1125, 1501, 1784 };

// From frame t: the pulses' envelope, the note, and a CH4 hit (nr42 0: none).
typedef struct { u8 t, env, note, nr43, nr42; } hit_t;
static const hit_t hits[] = {
#ifdef SPLASH_STING_B
    // Variant B: three even swells, then a straight roll into the tail.
    { 16, 0xF2, N_G1,  0x54, 0xF3 },
    { 30, 0x7A, N_G1,  0x00, 0x00 },
    { 40, 0xF1, N_BB1, 0x33, 0xD2 },
    { 50, 0x7A, N_F1,  0x00, 0x00 },
    { 58, 0xE1, N_G1,  0x11, 0x71 },
    { 62, 0xE1, N_G1,  0x11, 0x81 },
    { 66, 0xF2, N_D1,  0x54, 0xE3 },
#else
    { 16, 0xF2, N_G1,  0x54, 0xF3 },
    { 28, 0x79, N_G1,  0x00, 0x00 },
    { 36, 0xF1, N_BB1, 0x11, 0x71 },
    { 42, 0xF1, N_G1,  0x33, 0xD2 },
    { 50, 0xE1, N_F1,  0x00, 0x00 },
    { 54, 0xE1, N_G1,  0x11, 0x71 },
    { 58, 0xE1, N_BB1, 0x11, 0x81 },
    { 62, 0xF2, N_D1,  0x54, 0xE3 },
#endif
};
#define HITS (sizeof(hits) / sizeof(hits[0]))

// The wobble, by frames since the hit / 2: a filter opening and closing, as
// pulse widths and wave levels.
static const u8 wob_duty[4] = { 0x00, 0x40, 0x80, 0x40 };
static const u8 wob_wave[4] = { 0x40, 0x20, 0x20, 0x40 };

static void pulses(u16 p, u8 trigger) {
    u16 x = (u16)(2048u - p);
    NR13_REG = (u8)(x & 0xFF);
    NR14_REG = (u8)(trigger | (x >> 8));
    x = (u16)(2049u - (p >> 1));      // a hair sharp: the two beat
    NR23_REG = (u8)(x & 0xFF);
    NR24_REG = (u8)(trigger | (x >> 8));
}

// Volume 0 with the DACs left on, as every cut in the music (#1603, #1618):
// switching a DAC off is a step the speaker pops on. The wave is muted, not
// stopped; music_load_wave stops CH3 itself before it writes wave RAM.
static void silence(void) {
    NR10_REG = 0x00;
    NR12_REG = SONG_SILENT_ENV; NR14_REG = 0x80;
    NR22_REG = SONG_SILENT_ENV; NR24_REG = 0x80;
    NR32_REG = 0x00;
    NR41_REG = 0x00;
    NR42_REG = SONG_SILENT_ENV; NR44_REG = 0x80;
}

void splash_sting(u8 t) BANKED {
    const hit_t *h;
    u16 p;
    u8 i, d;
    if (t > STING_END) return;
    if (t == 0 || t == RISER_END || t == STING_END) { silence(); return; }
    if (t < RISER_END) {
        if (t == 1) {
            NR10_REG = 0x00;
            NR30_REG = 0x00;          // wave RAM only with CH3 stopped
            NR32_REG = 0x00;
            for (i = 0; i < 16; ++i)
                *((volatile u8 *)(0xFF30 + i)) = growl[i];
            NR30_REG = 0x80;
            NR12_REG = 0x3A; NR22_REG = 0x2A;
            NR41_REG = 0x00; NR42_REG = 0x1A;
        }
        // f = 131072 / (60 * (16 - t)): it climbs faster and faster.
        p = (u16)((u8)(DROP - t) * 60u);
        NR11_REG = NR21_REG = (t & 1) ? 0x40 : 0x80;
        pulses(p, t == 1 ? 0x80 : 0x00);
        NR43_REG = (u8)((u8)(7u - (t >> 1)) << 4);
        if (t == 1) NR44_REG = 0x80;
        return;
    }
    i = HITS;
    do { --i; } while (hits[i].t > t);
    h = &hits[i];
    d = (u8)(t - h->t);
    p = period[h->note];
    // The drop falls three octaves in seven frames.
    if (i == 0 && d < 7u) p = (u16)((p >> 3) * (u8)(d + 1u));
    if (d == 0) {
        NR12_REG = h->env;
        NR22_REG = h->env;
        if (h->nr42) {
            NR42_REG = h->nr42; NR43_REG = h->nr43; NR44_REG = 0x80;
        }
    }
    NR11_REG = NR21_REG = wob_duty[(d >> 1) & 3];
    pulses((t & 2) ? (u16)(p + 6u) : p, d ? 0x00 : 0x80);
    // CH3 is triggered once, from rest: a restart while it plays corrupts
    // wave RAM on DMG and pops on CGB. Later notes only change its pitch.
    i = (i == HITS - 1u && d >= 8u) ? (d < 18u ? 0x40 : d < 24u ? 0x60 : 0x00)
                                    : (d < 8u && t < DROP + 8u) ? 0x20
                                    : wob_wave[(d >> 1) & 3];
    NR32_REG = i;
    p = (u16)(2048u - p);
    NR33_REG = (u8)(p & 0xFF);
    NR34_REG = (u8)((t == DROP ? 0x80 : 0x00) | (p >> 8));
}

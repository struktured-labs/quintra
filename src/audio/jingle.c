#pragma bank 33
// Walk-in ditty (#435). An original, two-and-a-half second fanfare in C:
// a snare-roll pickup under a G-C-E-G rise, a bouncy E-G answer, then the
// big flat-six / flat-seven / tonic cadence (Ab - Bb - C) with a crash, and
// a cute 12.5%-duty E-G-C twinkle on top as the champion reaches the door.
//
// All four channels: CH2 lead (50% duty), CH1 harmony (25%) then twinkle,
// CH3 bass on its own triangle wave, CH4 snare/kick/crash. The stage music
// is frozen for the whole figure (music_tick and music_load_wave check
// jingle_state), so a track chosen under the ditty starts from its first row
// once the ditty ends, with its own wave shape restored.
//
// Write-only APU access: nothing here reads NRxx or palette ports, so the
// WasmBoy web player hears exactly what hardware does.

#include <gb/gb.h>

#include "audio/jingle.h"
#include "audio/music_data.h"
#include "audio/sfx.h"
#include "core/types.h"
#include "game/loop.h"
#include "game/screen.h"

BANKREF(jingle_play)

#define STEP_FRAMES 6
#define JINGLE_END  24          // 24 steps * 6 frames = 144 frames, 2.4 s
// Waiting for the room reveal never holds the music longer than this.
#define WAIT_LIMIT  150

// Channel selectors in the score.
#define J_HARM  1   // CH1, 25% duty
#define J_LEAD  2   // CH2, 50% duty
#define J_BASS  3   // CH3, note = wave freq index, arg = NR32 (0 = rest)
#define J_DRUM  4   // CH4, note = NR43, arg = NR42
#define J_TWINK 5   // CH1, 12.5% duty

// Pulse notes: x = 2048 - 131072 / f.
enum { P_G4, P_C5, P_EB5, P_E5, P_F5, P_G5, P_AB5, P_BB5, P_C6,
       P_E6, P_G6, P_C7 };
static const u16 pulse_freq[] = {
    1714, 1798, 1837, 1849, 1860, 1881, 1890, 1907, 1923,
    1949, 1964, 1985,
};
// Wave notes: x = 2048 - 65536 / f.
enum { W_G2, W_AB2, W_BB2, W_C3 };
static const u16 wave_freq[] = { 1379, 1417, 1486, 1547 };

// A rounded triangle: warm under the lead, still punchy at C3.
static const u8 jingle_wave[16] = {
    0x01, 0x23, 0x45, 0x67, 0x89, 0xAB, 0xCD, 0xEF,
    0xFE, 0xDC, 0xBA, 0x98, 0x76, 0x54, 0x32, 0x10,
};

#define SNARE 0x24
#define KICK  0x6A
#define CRASH 0x14

typedef struct { u8 step; u8 ch; u8 note; u8 arg; } jingle_event_t;

static const jingle_event_t score[] = {
    // Pickup: G4 C5 E5 over a rising snare roll.
    {  0, J_LEAD, P_G4,  0xB1 }, {  0, J_BASS, W_C3, 0x20 },
    {  0, J_DRUM, SNARE, 0x61 },
    {  1, J_LEAD, P_C5,  0xB1 }, {  1, J_DRUM, SNARE, 0x71 },
    {  2, J_LEAD, P_E5,  0xC1 }, {  2, J_DRUM, SNARE, 0x81 },
    // Arrival on G5, held, with a kick.
    {  3, J_LEAD, P_G5,  0xD3 }, {  3, J_HARM, P_E5, 0x93 },
    {  3, J_DRUM, KICK,  0xB1 },
    // Bouncy answer: E5-G5 staccato, bass drops to G2.
    {  6, J_LEAD, P_E5,  0xA1 }, {  6, J_BASS, W_G2, 0x20 },
    {  6, J_DRUM, SNARE, 0x41 },
    {  7, J_LEAD, P_G5,  0xB1 }, {  7, J_DRUM, SNARE, 0x41 },
    // Epic cadence: Ab ...
    {  8, J_LEAD, P_AB5, 0xD4 }, {  8, J_HARM, P_EB5, 0xA4 },
    {  8, J_BASS, W_AB2, 0x20 }, {  8, J_DRUM, CRASH, 0x93 },
    // ... Bb ...
    { 11, J_LEAD, P_BB5, 0xD4 }, { 11, J_HARM, P_F5, 0xA4 },
    { 11, J_BASS, W_BB2, 0x20 }, { 11, J_DRUM, KICK,  0xA1 },
    { 12, J_DRUM, SNARE, 0x71 }, { 13, J_DRUM, SNARE, 0x91 },
    // ... C! Long tonic, crash.
    { 14, J_LEAD, P_C6,  0xF5 }, { 14, J_HARM, P_G5, 0xB5 },
    { 14, J_BASS, W_C3, 0x20 },  { 14, J_DRUM, CRASH, 0xA5 },
    // Playful bass bounce under the held tonic.
    { 17, J_BASS, W_G2, 0x20 },  { 18, J_BASS, W_C3, 0x20 },
    { 18, J_DRUM, KICK,  0x81 },
    // The cute part: a tiny twinkle up to C7.
    { 19, J_TWINK, P_E6, 0x81 }, { 20, J_TWINK, P_G6, 0x91 },
    { 21, J_TWINK, P_C7, 0xA3 },
    { 22, J_BASS, 0,     0x00 },
};
#define SCORE_LEN (sizeof(score) / sizeof(score[0]))

u8 jingle_state;
u8 jingle_step;
u8 jingle_plays;
static u8 jingle_frame;
static u8 jingle_next;     // next score event
static u8 jingle_epoch;    // VBlank epoch the ditty started in
static u8 jingle_hold;     // 1 until that epoch has passed

static void pulse(u8 ch, u8 duty, u8 env, u16 freq) {
    if (ch == 2) {
        NR21_REG = duty;
        NR22_REG = env;
        NR23_REG = (u8)(freq & 0xFF);
        NR24_REG = (u8)(0x80 | (freq >> 8));
        return;
    }
    NR10_REG = 0x00;
    NR11_REG = duty;
    NR12_REG = env;
    NR13_REG = (u8)(freq & 0xFF);
    NR14_REG = (u8)(0x80 | (freq >> 8));
}

// Takes an index, not a pointer: SDCC 4.5.1 passed &jingle_step instead of
// &score[i] when the call followed the step compare (HL reused).
static void emit(u8 i) {
    const jingle_event_t *e = &score[i];
    u16 f;
    switch (e->ch) {
        case J_LEAD:  pulse(2, 0x80, e->arg, pulse_freq[e->note]); break;
        case J_HARM:  pulse(1, 0x40, e->arg, pulse_freq[e->note]); break;
        case J_TWINK: pulse(1, 0x00, e->arg, pulse_freq[e->note]); break;
        case J_BASS:
            if (!e->arg) { NR32_REG = 0x00; break; }
            f = wave_freq[e->note];
            NR30_REG = 0x80;
            NR31_REG = 0x00;
            NR32_REG = e->arg;
            NR33_REG = (u8)(f & 0xFF);
            NR34_REG = (u8)(0x80 | (f >> 8));
            break;
        default:
            NR42_REG = e->arg;
            NR43_REG = e->note;
            NR44_REG = 0x80;
            break;
    }
}

static void start(void) {
    u8 i;
    // Silence whatever the frozen sequencer left sounding, then load the
    // ditty's own wave (CH3 must be off while wave RAM is written).
    NR22_REG = 0x00; NR24_REG = 0x80;
    NR30_REG = 0x00;
    for (i = 0; i < 16; ++i)
        *((volatile u8 *)(0xFF30 + i)) = jingle_wave[i];
    NR30_REG = 0x80;
    // Keep the music's generated CH1/CH4 voices off the ditty.
    sfx_claim_channels(JINGLE_END * STEP_FRAMES, JINGLE_END * STEP_FRAMES);
    jingle_state = JINGLE_PLAYING;
    jingle_step = 0;
    jingle_frame = 0;
    jingle_next = 0;
    jingle_plays++;
    // audio_tick catches up after a long frame (a room load) by calling
    // jingle_tick once per missed VBlank. Hold step 0 until the next real
    // VBlank so that backlog cannot fast-forward the pickup notes.
    jingle_epoch = g_vbl_epoch;
    jingle_hold = 1;
}

void jingle_play(void) BANKED {
    start();
}

void jingle_queue(void) BANKED {
    // Also restarts a ditty cut short by a vignette skip: the room load
    // turns the LCD off, which stops VBlank and would stall it mid-tune.
    NR22_REG = 0x00; NR24_REG = 0x80;
    NR32_REG = 0x00;
    jingle_state = JINGLE_WAITING;
    jingle_frame = 0;
}


static void finish(void) {
    NR32_REG = 0x00;
    jingle_state = JINGLE_IDLE;
    // Restore the wave of whatever track was chosen while the ditty played.
    music_load_wave(music_wave_shape);
}

void jingle_tick(void) BANKED {
    if (jingle_state == JINGLE_WAITING) {
        // Start on the room reveal: room screen, LCD back on after the load.
        if ((loop_current_screen == SCREEN_ROOM && (LCDC_REG & LCDCF_ON))
            || ++jingle_frame >= WAIT_LIMIT)
            start();
        else return;
    }
    if (jingle_hold) {
        if (g_vbl_epoch == jingle_epoch) return;
        jingle_hold = 0;
    }
    if (jingle_frame == 0) {
        while (jingle_next < SCORE_LEN
               && score[jingle_next].step == jingle_step) {
            emit(jingle_next);
            jingle_next++;
        }
    }
    if (++jingle_frame < STEP_FRAMES) return;
    jingle_frame = 0;
    if (++jingle_step >= JINGLE_END) finish();
}

// Song mode (#1528): a whole song, row by row, beside the 32-section form.
//
// A boss theme converted from a Suno take keeps the take's length, tempo,
// melody, counter-line, bass and drums instead of arranging eight bars
// through the form. Four lanes, one byte a row, interleaved:
//   CH2 lead, CH1 counter-line, CH3 bass, CH4 drum.
// The home bank (music.c) reads a row under the song's bank; music_fx.c
// (bank 48) plays it. Each song's rows take a bank of their own, the highest free ones.
#ifndef QUINTRA_AUDIO_MUSIC_SONG_H
#define QUINTRA_AUDIO_MUSIC_SONG_H

#include <gb/gb.h>
#include "core/types.h"

// Note lanes (CH2, CH1, CH3): 0 rests (cuts the voice), 1 holds (the
// sounding note keeps ringing, no retrigger), otherwise a MIDI note minus
// 22. Pulse voices reach C2 (MIDI 36) and up, the wave bass C1 (MIDI 24) and
// up; a code below its voice's floor rests.
#define SONG_REST 0
#define SONG_HOLD 1
#define SONG_NOTE(midi) ((u8)((midi) - 22))
#define SONG_PULSE_FLOOR 36
#define SONG_WAVE_FLOOR  24
// Bit 7 on CH2/CH1/CH3 note lanes selects plucked/staccato articulation
// (decaying envelope + short timed gate cut); zero extra ROM bytes per row.
#define SONG_ARTIC      0x80
#define SONG_NOTE_MASK  0x7F

// Per-bar style byte (optional bar_style table in rows_bank; 0 = legacy flat):
//   bits 7..6: CH2 lead duty (0x00=12.5%, 0x40=25%, 0x80=50%, 0xC0=75%)
//   bits 5..4: CH1 counter duty (shifted << 2 for NR11)
//   bits 3..2: CH2 sustain envelope pace (0=flat, 1=pace 7, 2=pace 5, 3=pace 3)
//   bit  1:    CH1 pluck mode (0=pace 2, 1=crisp pace 1)
//   bit  0:    CH2 delayed vibrato enable on held lead notes
#define SONG_STYLE_VIB  0x01

// Drum lane (CH4): 0 is no hit (the last hit finishes), otherwise a
// music_fx.c kit piece (DR_*) plus one; bit 7 plays it at 5/8 volume.
#define SONG_DRUM_NONE 0
#define SONG_DRUM(piece) ((u8)((piece) + 1))
#define SONG_DRUM_SOFT 0x80

#define SONG_LANES 4

// A song's rows in ROM are packed (scripts/song_pack.py): a dictionary of its
// 255 most common rows, then a byte a row: an entry, or the escape and the
// row itself.
#define SONG_PACK_ESCAPE 255u
#define SONG_PACK_STREAM 1020u      // 255 entries of SONG_LANES

typedef struct {
    const u8 *rows;          // packed rows, in rows_bank
    u16 row_count;
    u16 loop_row;            // where the song continues after its last row
    u16 row_frames_q12;      // frames a row, 4.12 (< 15): the take's own tempo
    u8 rows_bank;
    u8 lead_duty;            // NR21
    u8 lead_envelope;        // NR22
    u8 counter_duty;         // NR11
    u8 counter_envelope;     // NR12
    u8 wave_level;           // NR32
    u8 wave_shape;           // music_load_wave
    const u8 *bar_gain;      // a volume 0..15 a bar, in rows_bank (0: all 15)
    u8 bar_shift;            // rows a bar = 1 << bar_shift (16 or 32)
    const u8 *bar_style;     // optional per-bar timbre/vibrato in rows_bank (0: legacy flat)
    const u8 *row_expr;      // optional dictionary of four velocity/sustain bytes per entry
    const u8 *bar_arp;       // optional per-bar CH1 30Hz chord arp intervals (hi=iv2, lo=iv1; 0: off)
    const u8 *row_fx;        // two bytes per four rows: dictionary index, then packed CH2 FX
    u8 expression_bank;     // zero shares rows_bank
} music_song_t;

// A bar's volume: the take's own loudness that bar, 15 at its loud bars.
// It scales the pulse envelopes, steps the wave level and softens drums.
#define SONG_GAIN_FULL 15

// The sequencer's song state (music.c, home bank). LAYER_SONG in
// music_layers selects it. Plain WRAM, so a test can start a song held in
// WRAM (rows_bank 0) without one in ROM.
#define LAYER_SONG 0x08
extern u8 music_playing;
extern u8 music_song_bank;
extern const u8 *music_song_rows;
extern const u8 *music_song_ptr;
extern u16 music_song_row;
extern u16 music_song_count;
extern u16 music_song_loop;
extern u16 music_song_row_q12;
extern u16 music_song_acc;
extern const u8 *music_song_gains;   // 0: every bar at full volume
extern u8 music_song_gain;           // this bar's
extern u8 music_song_bar_shift;      // rows a bar = 1 << it
extern const u8 *music_song_styles;  // 0: legacy flat envelopes/duties
extern u8 music_song_style;          // this bar's style byte
extern const u8 *music_song_exprs;   // 0: legacy flat velocity/pace
extern u8 music_song_expr;           // this row's expression byte
extern u8 music_song_expression_bank; // of row_expr, bar_arp and row_fx
extern const u8 *music_song_arps;    // 0: no hardware chord arpeggios
extern u8 music_song_arp;            // this bar's arp intervals (hi=iv2, lo=iv1)
extern const u8 *music_song_fxs;     // 0: no per-row micro-phrasing
extern u8 music_song_fx;             // this row's 2-bit micro-phrasing flags
// The voices' registers for this song, copied from its header.
enum { SONG_LEAD_DUTY, SONG_LEAD_ENV, SONG_COUNTER_DUTY, SONG_COUNTER_ENV,
    SONG_WAVE_LEVEL, SONG_VOICE_COUNT };
extern u8 music_song_voice[SONG_VOICE_COUNT];
extern u8 song_wave_base[16];        // #1557: the song's wave as loaded
extern u8 song_wave_gain;            // the gain the wave RAM holds
extern u8 song_wave_now[16];         // #1603: the wave RAM as last written

// #1603: a silent pulse/noise envelope that keeps the channel's DAC on
// (volume 0, increase, no sweep). NRx2 = 0x00 turns the DAC off: a pop.
#define SONG_SILENT_ENV 0x08

// Start a song if this track has one (music_song_start.c); 0 when it has none and
// the caller plays its form as before.
u8 music_song_select(u8 track_id) BANKED;
// Play one row (music_fx.c): each voice when SFX have released it.
// Per-frame song expressiveness (music_fx.c): staccato gates + CH2 delayed
// vibrato. Both are plain calls, not BANKED (#1669): music_song_frame is
// their only caller, and music_fx.c and music_song.c are both pinned to
// bank 48, so the BANKED trampoline was pure overhead every frame.
// test_music_song_mode checks the two files share a bank.
void music_song_play_row(u8 lead, u8 counter, u8 bass, u8 drum);
void music_song_expr_frame(void);
void music_song_expr_reset(void) BANKED;
// Reset the sequencer onto the song state already written (music_song.c).
void music_song_begin(u8 id) BANKED;
// One frame of a song (music_song.c): the next row when its time is due.
void music_song_frame(void) BANKED;
// Read 4 bytes under the song's bank (music.c, home): a row into
// music_song_cur, or four bars' gains.
extern u8 music_song_cur[SONG_LANES];
void music_song_read4(const u8 *src, u8 *dst);

#endif

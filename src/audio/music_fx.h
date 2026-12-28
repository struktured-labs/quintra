// Boss-theme section effects (#1430): the key lift, the doubled lead, the
// tapping arpeggio and dense drums a form byte asks for (music_score.h FX_*).
// music.c owns the sequencer; these run only in sections that carry an
// effect, so a stage theme (whose form bytes are bare motifs) pays one test.
#ifndef QUINTRA_AUDIO_MUSIC_FX_H
#define QUINTRA_AUDIO_MUSIC_FX_H

#include <gb/gb.h>
#include "core/types.h"

// music_layers bits private to the sequencer (music.c) and its voices.
#define LAYER_LONG        0x01
#define LAYER_HEART_OK  0x02
#define LAYER_DRIVE       0x04

// The sequencer state the effects read (music.c).
extern u8 music_section_fx;      // the current form byte's effect bits
extern u8 music_pulse_duty;
extern u8 music_active_bass;     // the bass note as written, before a lift
extern u16 music_scale;          // the track's pitch-class mask

// A score code lifted by the section's key lift: a lead code (T_C5..T_E6)
// moves up the chromatic table; a bass code (T_C3..T_B3) that passes B3
// continues on the octave table (T_C5 is C4 on the wave channel). Other
// codes (rest, tie) pass through.
u8 music_fx_lift_lead(u8 code) BANKED;
u8 music_fx_lift_bass(u8 code) BANKED;
// One score row on CH1 in a DOUBLE section: the lead (already lifted by
// the caller) an octave below. A tie sustains, a rest cuts. Called only when
// SFX have released CH1.
void music_fx_lead_ch1(u8 code) BANKED;
// Once a frame in a TAP section: every third frame one tap of the bar's chord on CH1, under the CH2 lead, in
// root, third, fifth, octave, fifth, third order, lifted with the section.
// restart (a section's first row) starts the figure again from its root.
void music_fx_tap(u8 restart) BANKED;
// Once a bar of a boss theme: step the heartbeat's level towards what the
// hero's health asks for (#1827), one of three steps a bar.
void music_fx_heart(void) BANKED;
// One score row's generated voices: CH1 harmony (the lead an octave below in
// a DOUBLE section, nothing in a TAP section, whose CH1 is the tap) and CH4
// percussion, each when SFX have released it.
void music_fx_voices(u8 lead, u8 boss) BANKED;
// #1456: a drum hit is a short frame program on CH4 (a kick's pitch drop,
// a snare's body then crack, a hard cut). While one runs, music_drum_hold is
// set and music_tick calls music_fx_drum_frame once a frame to advance it.
extern u8 music_drum_hold;
// The song at half volume for `frames`, under a warning (music_duck: frames left).
extern u8 music_duck;
void music_duck_for(u8 frames) BANKED;
void music_fx_drum_frame(void) BANKED;
// #1501: one row of the title, game over or victory cue's drum part.
void music_fx_home_drums(void) BANKED;

#endif

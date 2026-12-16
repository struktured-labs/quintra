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
#define LAYER_FRANTIC_OK  0x02
#define LAYER_DRIVE       0x04

// The sequencer state the effects read (music.c).
extern u8 music_section_fx;      // the current form byte's effect bits
extern u8 music_pulse_duty;
extern u8 music_active_bass;     // the bass note as written, before a lift
extern u8 music_active_harmony[36];

// A score code lifted by the section's key lift: a lead code (T_C5..T_E6)
// moves up the chromatic table; a bass code (T_C3..T_B3) that passes B3
// continues on the octave table (T_C5 is C4 on the wave channel). Other
// codes (rest, tie) pass through.
u8 music_fx_lift_lead(u8 code) BANKED;
u8 music_fx_lift_bass(u8 code) BANKED;
// One score row on CH1 in a DOUBLE or TAP section: the lead (already lifted
// by the caller), an octave below when doubling, at pitch under a tap. A tie
// sustains, a rest cuts. Called only when SFX have released CH1.
void music_fx_lead_ch1(u8 code) BANKED;
// One tap of the arpeggio on CH2, when the frame is a tap frame: root,
// third, fifth, octave and back over the bass chord, lifted. frame is the
// frame within the row; frantic taps every second frame, else twice a row.
void music_fx_tap(u8 frame, u8 row, u8 frantic) BANKED;
// One score row's generated voices: CH1 harmony (or the lead, in a DOUBLE
// or TAP section) and CH4 percussion, each when SFX have released it.
void music_fx_voices(u8 lead, u8 boss) BANKED;

#endif

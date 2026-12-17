#pragma bank 49   // new files pin to bank 32 and up; 49 has the room
// Boss-theme section effects (#1430). See music_fx.h.

#include <gb/gb.h>

#include "audio/music.h"
#include "audio/music_director.h"
#include "audio/music_fx.h"
#include "audio/music_score.h"
#include "audio/sfx.h"

// Hardware values for the codes the effects can sound (music.c's table,
// which lives in the home bank; a copy here keeps every effect in-bank).
static const u16 fx_freq[T_COUNT] = {
    0,0,
    1547,1575,1602,1627,1650,1673,1694,1714,1732,1750,1767,1783,
    1798,1812,1825,1837,1849,1860,1871,1881,1890,1899,1907,1915,
    1923,1930,1936,1943,1949,1954,1959,1964,
};

// Root, third, fifth, octave, fifth, third: a tapped figure over the chord.
static const u8 tap_shape[6] = { 0, 1, 2, 3, 2, 1 };
static u8 tap_clock;    // frames to the next tap
static u8 tap_step;     // where in tap_shape the next tap falls

u8 music_fx_lift_lead(u8 code) BANKED {
    u8 lift = music_section_fx >> 6;
    if (code >= T_C5 && code <= T_E6) code += lift;
    return code;
}

u8 music_fx_lift_bass(u8 code) BANKED {
    u8 s;
    if (code < T_C3 || code > T_B3) return code;
    s = (u8)(code - T_C3 + (music_section_fx >> 6));
    return s < 12 ? (u8)(T_C3 + s) : (u8)(T_C5 + s - 12);
}

static void ch1_note(u8 code, u8 envelope) {
    u16 f = fx_freq[code];
    NR10_REG = 0x00;
    NR11_REG = music_pulse_duty ^ 0x40;
    NR12_REG = envelope;
    NR13_REG = (u8)(f & 0xFF);
    NR14_REG = (u8)(0x80 | (f >> 8));
}

void music_fx_lead_ch1(u8 code) BANKED {
    if (code == T_HOLD) return;              // the tie keeps CH1 sounding
    if (code < T_C5 || code >= T_COUNT) {    // a rest cuts it
        NR12_REG = 0x00;
        NR14_REG = 0x80;
        return;
    }
    // Doubling: an octave below. The low pulse rows (T_C3..T_B3 read on a
    // pulse channel) sound C4..B4, an octave under T_C5..T_B5.
    ch1_note((u8)(code - (T_C5 - T_C3)), 0x93);
}

static u8 scale_has(u8 pitch) {
    while (pitch >= 12) pitch -= 12;
    return (music_scale & (u16)(1u << pitch)) != 0;
}

// Tone `phase` (0 root, 1 third, 2 fifth) of the triad on `root` (0-11) in
// the track's scale: a major or minor third, a perfect or flat fifth, the
// fifth folded down an octave past T_C5 + 16. Worked out on demand from
// music_scale (it was a 36-byte table in WRAM, #1433).
static u8 chord_tone(u8 root, u8 phase) {
    u8 pitch = root;
    if (phase == 1) pitch += scale_has((u8)(root + 4)) ? 4 : 3;
    else if (phase == 2) {
        pitch += scale_has((u8)(root + 7)) ? 7 : 6;
        if (pitch > 16) pitch -= 12;
    }
    return (u8)(T_C5 + pitch);
}

// Once a frame in a tapping section: a tap on CH1 every third frame (every
// other one in the frantic layer), sweeping the bar's chord in tap_shape
// order. restart starts the figure again from its root at a section start. CH1 is
// decoration here, so an SFX that holds it only silences the taps; the lead
// stays on CH2.
void music_fx_tap(u8 restart, u8 frantic) BANKED {
    u8 step, root, code;
    if (restart) tap_step = 0;      // the clock runs on: even spacing
    if (tap_clock) {
        --tap_clock;
        return;
    }
    tap_clock = frantic ? 1 : 2;
    step = tap_shape[tap_step];
    if (++tap_step >= 6) tap_step = 0;
    if (!sfx_music_ch1_clear()) return;
    if (music_active_bass < T_C3 || music_active_bass > T_B3) return;
    root = (u8)(music_active_bass - T_C3);
    code = music_fx_lift_lead(chord_tone(root, step == 3 ? 0 : step));
    if (step == 3) code += 12;               // the octave, after the lift
    // Past the table's top, the octave drops two: a low pulse row (T_C3..B3
    // sound C4..B4 on CH1) taps an octave under the root instead.
    if (code > T_G6) code -= 24;
    ch1_note(code, frantic ? 0xD1 : 0xB1);
}

// ---- The generated voices (moved out of the home bank, #1430) ----------

// A boss form never takes the stage themes' bare section-12 bridge (#1430):
// a Colossus theme keeps building through its middle.
#define BRIDGE_STEP() (music_form_step == 12 && !(music_layers & LAYER_FRANTIC_OK))

static void play_harmony(u8 lead) {
    u8 root;
    u8 phase;
    u8 code;
    u8 envelope;
    u16 note;
    if (!sfx_music_ch1_clear()) return;
    // #1430: a tapping section's CH1 is the tap (music_fx_tap); a doubled
    // one plays the lead an octave below.
    if (music_section_fx & FX_TAP) return;
    if (music_section_fx & FX_DOUBLE) {
        music_fx_lead_ch1(lead);
        return;
    }
    if (music_active_bass < T_C3 ||
        music_active_bass > T_B3 || BRIDGE_STEP()) return;

    if (music_layers & MUSIC_LAYER_FRANTIC) {
        // A sixteenth-note arpeggio over the bass chord: short plucks.
        envelope = 0x71;
        phase = music_pattern_row;
    } else {
        if (!(music_mix_harmony_mask
            & (u8)(1u << (music_pattern_row & 0x07)))) return;
        envelope = music_mix_harmony_envelope;
        phase = (u8)((music_pattern_row >> 1) + music_form_step
            + music_health_tier + music_relic_tier);
    }

    root = music_active_bass - T_C3;
    while (phase >= 3) phase -= 3;
    code = chord_tone(root, phase);
    if (music_section_fx) code = music_fx_lift_lead(code);
    note = fx_freq[code];
    NR10_REG = 0x00;
    NR11_REG = music_pulse_duty ^ 0x40;
    NR12_REG = envelope;
    NR13_REG = (u8)(note & 0xFF);
    NR14_REG = (u8)(0x80 | (note >> 8));
}

static void play_percussion(u8 boss) {
    u8 beat = music_pattern_row & 0x07;
    u8 bit = (u8)(1u << beat);
    u8 strong = music_drum_strong, soft = music_drum_soft;
    // #1430: dense sections, and the frantic layer everywhere, drive a kick
    // every beat and a snare between.
    if (music_section_fx & FX_DENSE || (music_layers & MUSIC_LAYER_FRANTIC)) {
        strong |= 0x11;
        soft |= 0x44;
    }
    // A boss theme drums from its first bar; stage themes keep their intro.
    if (!sfx_music_ch4_clear() || (music_form_step < 2 && !boss)
        || BRIDGE_STEP()
        || music_context == MUSIC_CONTEXT_SANCTUARY
        || music_context == MUSIC_CONTEXT_MERCHANT) return;
    // Explore drums decay in one envelope step a volume (period 1, about
    // 78 ms from volume 5). With period 2 a hit lasted ~156 ms, as long as
    // a 9-frame row, so the 15-bit hits ran together into a continuous
    // surf-like hiss the moment combat stopped covering CH4 (#192).
    if (strong & bit) {
        NR42_REG = (boss || music_context == MUSIC_CONTEXT_MINIBOSS)
            ? 0x82 : 0x51;
        NR43_REG = music_drum_timbre;
    } else if (soft & bit) {
        NR42_REG = (boss || music_context == MUSIC_CONTEXT_MINIBOSS)
            ? 0x72 : 0x41;
        NR43_REG = music_drum_timbre ^ 0x08;
    } else if (music_health_tier == 3 && (beat == 0 || beat == 4)) {
        NR42_REG = 0x62; NR43_REG = 0x55;
    } else if ((music_context == MUSIC_CONTEXT_MINIBOSS
            || music_threat_tier >= 3) && !(beat & 1)) {
        NR42_REG = 0x42; NR43_REG = music_drum_timbre ^ 0x10;
    } else if (music_layers & MUSIC_LAYER_FRANTIC
            || (music_section_fx & FX_DENSE)) {
        NR42_REG = 0x31; NR43_REG = 0x00;   // a closed hat, one step a volume
    } else return;
    NR44_REG = 0x80;
}

void music_fx_voices(u8 lead, u8 boss) BANKED {
    play_harmony(lead);
    play_percussion(boss);
}

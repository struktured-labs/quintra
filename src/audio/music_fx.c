#pragma bank 48   // pinned: banks 1-31 are full; 49 filled up once Harkstone landed (#1464)
// Boss-theme section effects (#1430). See music_fx.h.

#include <gb/gb.h>

#include "audio/music.h"
#include "audio/music_director.h"
#include "audio/music_fx.h"
#include "audio/music_song.h"
#include "audio/music_score.h"
#include "audio/sfx.h"
#include "game/player.h"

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
        NR12_REG = 0x08;                     // volume 0, DAC kept on (no pop)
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

// Once a frame in a tapping section: a tap on CH1 every third frame, sweeping
// the bar's chord in tap_shape order. restart starts the figure again from its root at a section start. CH1 is
// decoration here, so an SFX that holds it only silences the taps; the lead
// stays on CH2.
void music_fx_tap(u8 restart) BANKED {
    u8 step, root, code;
    if (restart) tap_step = 0;      // the clock runs on: even spacing
    if (tap_clock) {
        --tap_clock;
        return;
    }
    tap_clock = 2;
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
    ch1_note(code, 0xB1);
}

// ---- The generated voices (moved out of the home bank, #1430) ----------

// A boss form never takes the stage themes' bare section-12 bridge (#1430):
// a Colossus theme keeps building through its middle.
#define BRIDGE_STEP() (music_form_step == 12 && !(music_layers & LAYER_HEART_OK))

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

    if (!(music_mix_harmony_mask
        & (u8)(1u << (music_pattern_row & 0x07)))) return;
    envelope = music_mix_harmony_envelope;
    phase = (u8)((music_pattern_row >> 1) + music_form_step
        + music_health_tier + music_relic_tier);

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

// ---- Drums (#1456) ------------------------------------------------------
//
// CH4 plays a small kit. Each piece is a short frame program: one
// (NR42, NR43) step a frame, so a kick can fall in pitch and every hit can
// stop dead instead of ringing into the next. One step:
//   DR_KEEP, poly   change the noise clock only (no retrigger)
//   env, poly       retrigger with this envelope
//   DR_CUT          silence CH4 (volume 0) and end
//   DR_END          end, letting the envelope finish on its own
// NR43 is shift << 4 | width << 3 | divisor: a larger shift is a lower,
// darker noise. Before #1456 every hit was one noise colour (the soft hit
// flipped the 7-bit width bit), and a boss's two masks covered all eight
// rows with ~250 ms envelopes, so it read as one hammer on every eighth.
#define DR_KEEP 0xFF
#define DR_CUT  0x00
#define DR_END  0xFE
#define DR_LEN  10          // bytes a program: four steps and a terminator

enum {
    DR_KICK_PUNCH, DR_KICK_DEEP, DR_KICK_TIGHT, DR_KICK_BOOM,
    DR_SNARE_CRISP, DR_SNARE_FAT, DR_SNARE_CLAP, DR_SNARE_DARK,
    DR_HAT, DR_HAT_GHOST, DR_HAT_OPEN, DR_CRASH,
    DR_TOM_HI, DR_TOM_MID, DR_TOM_LO, DR_SNARE_GHOST,
    DR_COUNT,
    // Past the pieces a score can name.
    DR_HEART = DR_COUNT
};

static const u8 drum_program[DR_COUNT + 1][DR_LEN] = {
    // Kicks: low 15-bit noise whose clock falls each frame (~4 kHz to
    // ~300 Hz for 0x44..0x77): a thump that drops, then a cut. Measured
    // steady, 0x77 is 97% under 1 kHz; 7-bit mode stays a bright buzz.
    { 0xF1,0x44, DR_KEEP,0x55, DR_KEEP,0x66, DR_KEEP,0x77, DR_CUT,0 },
    { 0xF1,0x55, DR_KEEP,0x66, DR_KEEP,0x77, DR_KEEP,0x77, DR_CUT,0 },
    { 0xE1,0x44, DR_KEEP,0x55, DR_KEEP,0x66, DR_CUT,0,     0,0 },
    { 0xF1,0x55, DR_KEEP,0x66, DR_KEEP,0x77, DR_KEEP,0x77, DR_END,0 },
    // Snares: one frame of low body, then the bright crack, cut at ~70 ms.
    // Every piece an exploration theme can play decays one envelope step
    // a volume (period 1): #192's surf hiss was 15-bit hits on period 2.
    { 0xC1,0x44, DR_KEEP,0x21, DR_KEEP,0x21, DR_KEEP,0x22, DR_CUT,0 },
    { 0xD1,0x55, DR_KEEP,0x32, DR_KEEP,0x32, DR_KEEP,0x33, DR_CUT,0 },
    { 0xB1,0x33, DR_KEEP,0x10, DR_KEEP,0x11, DR_CUT,0,     0,0 },
    { 0xC1,0x55, DR_KEEP,0x24, DR_KEEP,0x24, DR_KEEP,0x25, DR_CUT,0 },
    // Hats: the top of the noise range, two frames (one for a ghost).
    { 0x61,0x00, DR_KEEP,0x00, DR_CUT,0,     0,0,          0,0 },
    { 0x31,0x00, DR_CUT,0,     0,0,          0,0,          0,0 },
    // Open hat and crash ring on their envelopes (the next hit cuts them).
    // Both play only under a boss, a crowd or a dense section.
    { 0x73,0x01, DR_END,0,     0,0,          0,0,          0,0 },
    { 0xA5,0x44, DR_KEEP,0x11, DR_END,0,     0,0,          0,0 },
    // Toms for fills: the kick's falling clock, shorter and higher.
    { 0xD1,0x33, DR_KEEP,0x44, DR_KEEP,0x44, DR_CUT,0,     0,0 },
    { 0xD1,0x44, DR_KEEP,0x55, DR_KEEP,0x55, DR_CUT,0,     0,0 },
    { 0xD1,0x55, DR_KEEP,0x66, DR_KEEP,0x66, DR_CUT,0,     0,0 },
    // A ghost snare for rolls: the crack alone, quiet and short.
    { 0x61,0x21, DR_KEEP,0x21, DR_CUT,0,     0,0,          0,0 },
    // The heartbeat: the bottom of a kick alone, no click. heart_beat sets the
    // volume and starts it, so the first step is never read.
    { 0x00,0x66, DR_KEEP,0x77, DR_KEEP,0x77, DR_CUT,0,     0,0 },
};

// The running program: drum_step indexes drum_program[drum_piece & 0x7F].
// DRUM_SOFT (bit 7 of drum_piece) plays it at 5/8 volume: exploration
// drums sit under the melody; a boss, a crowd or a dense section hits full.
// music_drum_hold tells music_tick (home bank) to call music_fx_drum_frame.
#define DRUM_SOFT 0x80
u8 music_drum_hold;
static u8 drum_piece;
static u8 drum_step;

static u8 song_env(u8 env);
u8 music_duck;               // frames the song plays at half volume
// The lead's last note, for a duck that starts in the middle of it.
static u16 lead_note;
static u8 lead_env, lead_age;       // its envelope (0 none), frames since
#define HEART_TAIL  0x04     // start the owed beat when the running hit ends
static u8 heart_due;         // the owed beat; the last lub's sixteenth above it
static void heart_play(void);
void song_wave_write(void);

static void drum_run(void) {
    const u8 *p = &drum_program[drum_piece & 0x7F][drum_step];
    u8 env = p[0];
    if (env == DR_END) {
        music_drum_hold = 0;
        return;
    }
    if (env == DR_CUT) {
        if (heart_due & HEART_TAIL) {
            heart_play();
            return;
        }
        // Volume 0, DAC on: the hit stops this frame without the pop a
        // DAC switch-off makes.
        NR42_REG = 0x08;
        NR44_REG = 0x80;
        music_drum_hold = 0;
        return;
    }
    if (env == DR_KEEP) {
        NR43_REG = p[1];            // a new noise clock, same envelope
    } else {
        if (drum_piece & DRUM_SOFT) {
            u8 vol = env >> 4;
            vol = (u8)((vol >> 1) + (vol >> 3));    // 15 -> 8, 12 -> 7, 6 -> 3
            env = (u8)((vol << 4) | (env & 0x0F));
        }
        // #1557: a song's hit follows the bar's gain, as its voices do.
        if (music_layers & LAYER_SONG) {
            env = song_env(env);
            if (!env) env = 0x08;               // silent, DAC kept on (no pop)
        }
        NR42_REG = env;
        NR43_REG = p[1];
        NR44_REG = 0x80;
    }
    drum_step += 2;
    if (drum_step >= DR_LEN) music_drum_hold = 0;
}

static u8 drum_soft;   // play_percussion's choice for this row's hit

static void drum_hit(u8 piece) {
    drum_piece = piece | drum_soft;
    drum_step = 0;
    music_drum_hold = 1;
    drum_run();
}

void music_fx_drum_frame(void) BANKED {
    // An SFX that took CH4 owns it until it releases: drop the hit.
    if (!sfx_music_ch4_clear()) {
        music_drum_hold = 0;
        return;
    }
    drum_run();
}

// #1827: the low-HP heartbeat, a boss theme's only answer to a dying hero: a
// lub on the sixth sixteenth of each half bar and a dub two sixteenths on. The
// kit comes first. A beat takes the first sixteenth that is empty, or where
// only a short hat plays, as that hat's tail; a kick, a snare or a ringing
// cymbal is never cut.
#define HEART_LUB   0x01     // which beat is owed
#define HEART_DUB   0x02

void music_fx_heart(void) BANKED {
    u8 level = music_layers & MUSIC_HEART_LEVEL;
    if (player.hp && player.hp <= MUSIC_LOW_HP) {
        if (level < MUSIC_HEART_LEVEL) level += MUSIC_HEART_STEP;
    } else if (level) level -= MUSIC_HEART_STEP;
    music_layers &= (u8)~(MUSIC_HEART_LEVEL | MUSIC_LAYER_HEART);
    if (level) music_layers |= (u8)(level | MUSIC_LAYER_HEART);
    else heart_due = 0;
}

static void heart_play(void) {
    // A third of the full volume a level; the dub two thirds of the lub.
    static const u8 lub[4] = { 0, (MUSIC_HEART_VOL + 2) / 3,
        (MUSIC_HEART_VOL * 2 + 1) / 3, MUSIC_HEART_VOL };
    static const u8 dub[4] = { 0, (MUSIC_HEART_VOL * 2 + 8) / 9,
        (MUSIC_HEART_VOL * 4 + 4) / 9, (MUSIC_HEART_VOL * 2 + 1) / 3 };
    u8 level = (u8)((music_layers & MUSIC_HEART_LEVEL) >> 4);
    u8 env;
    if (heart_due & HEART_LUB) {
        env = lub[level];
        heart_due = (u8)((heart_due & 0xF0) | HEART_DUB);
    } else {
        env = dub[level];
        heart_due = 0;
    }
    env = (u8)(env << 4) | 0x02;
    if (music_layers & LAYER_SONG) env = song_env(env);
    if (!(env & 0xF0)) env = 0x08;      // silent, DAC kept on (no pop)
    NR42_REG = env;
    NR43_REG = 0x66;
    NR44_REG = 0x80;
    drum_piece = DR_HEART;
    drum_step = 2;
    music_drum_hold = 1;
}

// One sixteenth (0..15 in the bar) while the heartbeat plays: hit is the row's
// own piece, or 0xFF. CH4 is ours (the caller asked).
static void heart_step(u8 sixteenth, u8 hit) {
    heart_due &= (u8)~HEART_TAIL;
    if ((sixteenth & 7) == 5) heart_due = (u8)((sixteenth << 4) | HEART_LUB);
    else if (!heart_due || ((heart_due & HEART_DUB)
             && ((u8)(sixteenth - (heart_due >> 4)) & 15) < 2)) return;
    if (hit == 0xFF && !music_drum_hold) {
        if (heart_due & HEART_LUB)
            heart_due = (u8)((sixteenth << 4) | HEART_LUB);
        heart_play();
    } else if (hit == 0xFF || hit == DR_HAT || hit == DR_HAT_GHOST) {
        if (heart_due & HEART_LUB)
            heart_due = (u8)((sixteenth << 4) | HEART_LUB);
        heart_due |= HEART_TAIL;
    } else if (hit == DR_HAT_OPEN || hit == DR_CRASH) heart_due = 0;
}

// The kit a track asked for: music_drum_timbre bits 0-1 the snare, 2-3 the
// kick, 4-5 the fill (0 snare roll, 1 tom run, 2 a two-hit pickup, 3 toms
// and roll in turn), bit 6 an open hat on the last eighth of the bar.
#define KIT_SNARE()  (DR_SNARE_CRISP + (music_drum_timbre & 0x03))
#define KIT_KICK()   (DR_KICK_PUNCH + ((music_drum_timbre >> 2) & 0x03))
#define KIT_FILL()   ((music_drum_timbre >> 4) & 0x03)
#define KIT_OPEN_HAT 0x40

// Fills on the last four rows (a beat) of a phrase. Each row: a piece, or 0
// for a rest (row index into the bar's 16 sixteenths, 12..15).
static const u8 fill_shape[4][4] = {
    { DR_SNARE_GHOST, DR_SNARE_GHOST, 0xFE, 0xFE },   // roll into the 1
    { DR_TOM_HI, DR_TOM_HI, DR_TOM_MID, DR_TOM_LO },  // tom run
    { 0xFE, 0, 0xFE, 0xFE },                           // pickup
    { DR_TOM_HI, DR_TOM_MID, 0xFE, DR_TOM_LO },        // toms and a crack
};

static void play_percussion(u8 boss) {
    u8 row = music_pattern_row;          // a sixteenth: 16 rows a bar
    u8 eighth = row >> 1;
    u8 bit = (u8)(1u << eighth);
    u8 kick = music_drum_strong, snare = music_drum_soft;
    u8 dense = music_section_fx & FX_DENSE;
    u8 heavy = boss || music_context == MUSIC_CONTEXT_MINIBOSS
        || music_threat_tier >= 3;
    u8 piece, crash;
    drum_soft = (heavy || dense) ? 0 : DRUM_SOFT;
    // A boss theme drums from its first bar; stage themes keep their intro.
    if (!sfx_music_ch4_clear() || (music_form_step < 2 && !boss)
        || BRIDGE_STEP()
        || music_context == MUSIC_CONTEXT_SANCTUARY
        || music_context == MUSIC_CONTEXT_MERCHANT) return;
    // #1430's dense sections: kick on 1 and 3, the
    // backbeat on 2 and 4, a sixteenth kick pushing into beat 3 (unless
    // the groove already kicks on the "and" of 2), and
    // sixteenth hats. Outside a boss fight the critical-health heartbeat is a
    // kick on 1 and 3; under a boss theme it is heart_beat (#1827).
    if (dense || (music_health_tier == 3 && !boss)) kick |= 0x11;
    if (dense) snare |= 0x44;

    // A crash opens each act (sections 0, 8, 16, 24) and a stage theme's
    // first drummed bar; the hats rest under it for the beat. In
    // exploration the act opens on a kick instead: a crash rings on a long
    // envelope, #192's surf hiss.
    crash = (music_form_step & 0x07) == 0 || (!boss && music_form_step == 2);
    if (row == 0 && crash) {
        drum_hit((heavy || dense) ? DR_CRASH : KIT_KICK());
        return;
    }

    // A fill on the last beat of every fourth bar (a tom run every
    // eighth bar when the kit's fill is a roll), and of every second bar
    // in a dense section.
    if (row >= 12 && ((music_form_step & 0x03) == 0x03
            || (dense && (music_form_step & 0x01)))) {
        u8 shape = KIT_FILL();
        if (shape == 0 && (music_form_step & 0x07) == 0x07) shape = 1;
        piece = fill_shape[shape][row - 12];
        if (piece == 0xFE) piece = KIT_SNARE();
        if (piece) drum_hit(piece);
        return;
    }

    if (!(row & 1)) {
        if (snare & bit) { drum_hit(KIT_SNARE()); return; }
        if (kick & bit)  { drum_hit(KIT_KICK()); return; }
        if (eighth == 7 && (music_drum_timbre & KIT_OPEN_HAT)
                && (heavy || dense)) {
            drum_hit(DR_HAT_OPEN);
            return;
        }
        // Eighth hats: always under a boss or a crowd, from the fourth
        // section of a stage theme, every other eighth before that.
        if (crash && row < 4) return;
        if (heavy || dense || music_form_step >= 4 || !(eighth & 1))
            drum_hit(DR_HAT);
        return;
    }
    // Odd rows: the sixteenth push into beat 3 and sixteenth ghost hats
    // in a dense section; otherwise CH4 lets the last hit finish.
    if (dense && row == 7 && !(kick & 0x08)) { drum_hit(KIT_KICK()); return; }
    if (boss && (music_layers & MUSIC_LAYER_HEART)) {
        heart_step(row, 0xFF);
        return;
    }
    if (dense && !(crash && row < 4)) drum_hit(DR_HAT_GHOST);
}

// #1501: the home cues (title, game over, victory and the ending/credits
// behind it) have no form, so play_percussion never runs for them. Each
// gets a two-bar part of its own, one piece a sixteenth (32 rows, the cue's
// whole loop); HD_REST is silence. Title and game over play soft (5/8
// volume, under the melody); victory is a full-volume march.
#define HD_REST 0xFF
static const u8 home_drums[3][32] = {
    // Title: a slow half-time pulse, deep kick, dark backbeat on 3, hats on
    // the quarters, a tom pickup into the loop.
    { DR_KICK_DEEP, HD_REST, HD_REST, HD_REST, DR_HAT, HD_REST, HD_REST, HD_REST,
      DR_SNARE_DARK, HD_REST, DR_HAT_GHOST, HD_REST, DR_HAT, HD_REST, HD_REST, HD_REST,
      DR_KICK_DEEP, HD_REST, HD_REST, HD_REST, DR_HAT, HD_REST, DR_KICK_DEEP, HD_REST,
      DR_SNARE_DARK, HD_REST, DR_HAT_GHOST, HD_REST, DR_TOM_MID, HD_REST, DR_TOM_LO, HD_REST },
    // Game over: a boom on each bar line and a low tom answer; nothing
    // bright.
    { DR_KICK_BOOM, HD_REST, HD_REST, HD_REST, HD_REST, HD_REST, HD_REST, HD_REST,
      HD_REST, HD_REST, HD_REST, HD_REST, DR_TOM_LO, HD_REST, HD_REST, HD_REST,
      DR_KICK_BOOM, HD_REST, HD_REST, HD_REST, HD_REST, HD_REST, HD_REST, HD_REST,
      DR_TOM_MID, HD_REST, HD_REST, HD_REST, DR_TOM_LO, HD_REST, HD_REST, HD_REST },
    // Victory: a crash, a march snare with ghost drags, kicks on the
    // beats; the final C chords are stabbed (crash, two cracks, a boom)
    // and toms roll back into the loop.
    { DR_CRASH, HD_REST, HD_REST, HD_REST, DR_SNARE_CRISP, HD_REST, DR_SNARE_GHOST, HD_REST,
      DR_KICK_PUNCH, HD_REST, DR_KICK_PUNCH, HD_REST, DR_SNARE_CRISP, HD_REST, DR_SNARE_GHOST, DR_SNARE_GHOST,
      DR_KICK_PUNCH, HD_REST, DR_HAT, HD_REST, DR_SNARE_CRISP, HD_REST, DR_KICK_PUNCH, HD_REST,
      DR_CRASH, DR_SNARE_CRISP, DR_SNARE_CRISP, HD_REST, DR_KICK_BOOM, HD_REST, DR_TOM_MID, DR_TOM_LO },
};

void music_fx_home_drums(void) BANKED {
    u8 cue, piece;
    if (music_track_id == MUSIC_TITLE) cue = 0;
    else if (music_track_id == MUSIC_GAMEOVER) cue = 1;
    else if (music_track_id == MUSIC_VICTORY) cue = 2;
    else return;
    if (!sfx_music_ch4_clear()) return;
    piece = home_drums[cue][music_row & 31];
    if (piece == HD_REST) return;
    drum_soft = (cue == 2) ? 0 : DRUM_SOFT;
    drum_hit(piece);
}

// ---- Song mode (#1528) -----------------------------------------------
//
// A song row names real pitches (music_song.h: a MIDI note minus 22), not
// the form's C3-B3 / C5-E6 score codes, so a converted take keeps its range.
// The pulse period of the lowest octave, x16: 131072 * 16 / f for C2..B2.
// The wave channel's 65536 / f is the same table an octave lower, so one
// table serves both: each octave up halves the period.
// The reference the table below was computed from, and that
// test_music_song_mode checks it against (#1669):
//   song_period16[12] = {
//       32063, 30264, 28565, 26962, 25449, 24020,
//       22672, 21400, 20199, 19065, 17995, 16985,
//   }
// register = 2048 - ((song_period16[s % 12] + (1 << (o - 1))) >> o),
// o = 4 + s / 12.

// The register value for a note `semis` semitones above the voice's floor.
// #1669: song_freq's octave loop and variable shift, precomputed for
// every semitone a lane byte can reach (pulse 0..113, wave 0..125).
// test_music_song_mode checks it entry by entry against song_period16.
static const u16 song_period[126] = {
    44, 156, 263, 363, 457, 547, 631, 710, 786,
    856, 923, 986, 1046, 1102, 1155, 1205, 1253, 1297,
    1339, 1379, 1417, 1452, 1486, 1517, 1547, 1575, 1602,
    1627, 1650, 1673, 1694, 1714, 1732, 1750, 1767, 1783,
    1798, 1812, 1825, 1837, 1849, 1860, 1871, 1881, 1890,
    1899, 1907, 1915, 1923, 1930, 1936, 1943, 1949, 1954,
    1959, 1964, 1969, 1974, 1978, 1982, 1985, 1989, 1992,
    1995, 1998, 2001, 2004, 2006, 2009, 2011, 2013, 2015,
    2017, 2018, 2020, 2022, 2023, 2025, 2026, 2027, 2028,
    2029, 2030, 2031, 2032, 2033, 2034, 2035, 2036, 2036,
    2037, 2038, 2038, 2039, 2039, 2040, 2040, 2041, 2041,
    2041, 2042, 2042, 2042, 2043, 2043, 2043, 2044, 2044,
    2044, 2044, 2045, 2045, 2045, 2045, 2045, 2045, 2046,
    2046, 2046, 2046, 2046, 2046, 2046, 2046, 2046, 2047,
};

// #1669: song_env's vol * gain / 15 (x17/256, rounded; a sounding voice
// keeps volume 1 at any gain above 0), tabled as [gain << 4 | vol].
static const u8 song_gain_vol[256] = {
    0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
    0, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1,
    0, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 2, 2, 2, 2,
    0, 1, 1, 1, 1, 1, 1, 1, 2, 2, 2, 2, 2, 3, 3, 3,
    0, 1, 1, 1, 1, 1, 2, 2, 2, 2, 3, 3, 3, 3, 4, 4,
    0, 1, 1, 1, 1, 2, 2, 2, 3, 3, 3, 4, 4, 4, 5, 5,
    0, 1, 1, 1, 2, 2, 2, 3, 3, 4, 4, 4, 5, 5, 6, 6,
    0, 1, 1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 6, 6, 7, 7,
    0, 1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 6, 6, 7, 7, 8,
    0, 1, 1, 2, 2, 3, 4, 4, 5, 5, 6, 7, 7, 8, 8, 9,
    0, 1, 1, 2, 3, 3, 4, 5, 5, 6, 7, 7, 8, 9, 9, 10,
    0, 1, 1, 2, 3, 4, 4, 5, 6, 7, 7, 8, 9, 9, 10, 11,
    0, 1, 2, 2, 3, 4, 5, 6, 6, 7, 8, 9, 10, 10, 11, 12,
    0, 1, 2, 3, 3, 4, 5, 6, 7, 8, 9, 9, 10, 11, 12, 13,
    0, 1, 2, 3, 4, 5, 6, 7, 7, 8, 9, 10, 11, 12, 13, 14,
    0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15,
};

// semis: 0..125 (a lane byte's note code, 2..127, less its channel floor).
#define song_freq(semis) (song_period[(semis)])

// An envelope's start volume scaled by this bar's gain: vol * gain / 15,
// rounded (x17/256), so gain 15 keeps every volume exactly. A voice or hit
// that sounds keeps volume 1 in any bar whose gain is above 0: a quiet bar
// plays its notes and hits quietly, it does not drop them (#1557).
static u8 song_env(u8 env) {
    u8 gain = music_duck ? (u8)((music_song_gain + 1u) >> 1) : music_song_gain;
    u8 vol = song_gain_vol[(u8)((u8)(gain << 4) | (env >> 4))];
    return vol ? (u8)((vol << 4) | (env & 0x0F)) : SONG_SILENT_ENV;
}

// #1603: a pulse rest or cut retriggers at volume 0 with the DAC kept on.
// NRx2 = 0x00 turns the channel's DAC off, a full-scale step to the analog
// midpoint and back at the next note: a pop on every rest (Carmelo heard
// 300-440 a track). 0x08 alone would not do: without a trigger the channel
// keeps its current volume. CH4 has always muted this way.
static void song_ch2_mute(void) {
    lead_env = 0;
    NR22_REG = SONG_SILENT_ENV;
    NR24_REG = 0x80;
}

static void song_ch1_mute(void) {
    NR12_REG = SONG_SILENT_ENV;
    NR14_REG = 0x80;
}

// #1557: the wave channel's output level has 4 steps, too coarse for a
// bar's gain, so the gain scales the wave's samples instead: each 4-bit
// sample about the midpoint, s' = 8 + (s - 8) * gain / 15 (gain 15 keeps the
// song's wave exactly). song_wave_base holds the song's wave as loaded;
// song_wave_gain is the gain the wave RAM holds now. Rewritten only on a
// bass trigger in a bar whose gain differs, with the channel stopped first.
u8 song_wave_base[16];
u8 song_wave_gain;
// #1603: the wave RAM as last written. Stopping CH3 to write it turns its
// DAC off for ~0.7 ms (a click), which real CGB needs: wave RAM written
// while the channel plays lands on whatever byte it is reading. So the
// write happens only when the scaled bytes differ from these.
u8 song_wave_now[16];

// The rewrite runs on most bar starts (calibrated gains move bar to bar),
// so it multiplies nothing: a 16-entry nibble map for this gain, built by
// adding gain * 17 once per step out from the midpoint. With C's
// truncating division the scale is symmetric, so for k = 1..8
// map[8 +- k] = 8 +- ((k * gain * 17 + 128) >> 8): exactly
// 8 + (d * gain * 17 +- 128) / 256 at d = +-k.
static void song_wave_scale(void) {
    u8 map[16];
    u8 i, b, v;
    u16 acc = 0;
    u8 step = (u8)((music_song_gain << 4) + music_song_gain);   // gain * 17 <= 255
    map[8] = 8;
    for (i = 1; i <= 8; ++i) {
        acc += step;
        v = (u8)((acc + 128u) >> 8);
        map[(u8)(8 - i)] = (u8)(8 - v);
        if (i < 8) map[(u8)(8 + i)] = (u8)(8 + v);
    }
    song_wave_gain = music_song_gain;
    v = 0;
    for (i = 0; i < 16; ++i) {
        b = song_wave_base[i];
        b = (u8)((map[b >> 4] << 4) | map[b & 0x0F]);
        if (b != song_wave_now[i]) {
            song_wave_now[i] = b;
            v = 1;
        }
    }
    if (!v) return;                 // same samples: leave CH3 running
    song_wave_write();
}

// The one place song mode stops CH3 (DAC off) mid-song: a real change of
// samples (#1603 counts these).
// The samples are scaled before the DAC goes off, and the copy is unrolled
// (16 absolute loads and stores, ~450 cycles), so the window is ~0.1 ms
// where it was ~0.7 ms with the scaling inside it.
#define WAVE_PUT(k) (*((volatile u8 *)(0xFF30 + (k))) = song_wave_now[(k)])
void song_wave_write(void) {
    NR30_REG = 0x00;
    WAVE_PUT(0);  WAVE_PUT(1);  WAVE_PUT(2);  WAVE_PUT(3);
    WAVE_PUT(4);  WAVE_PUT(5);  WAVE_PUT(6);  WAVE_PUT(7);
    WAVE_PUT(8);  WAVE_PUT(9);  WAVE_PUT(10); WAVE_PUT(11);
    WAVE_PUT(12); WAVE_PUT(13); WAVE_PUT(14); WAVE_PUT(15);
    NR30_REG = 0x80;
}

// The wave level: the song's own, or off at gain 0.
static u8 song_wave_level(void) {
    u8 level = music_song_gain ? music_song_voice[SONG_WAVE_LEVEL] : 0;
    // NR32: 0x20 full, 0x40 half, 0x60 a quarter.
    if (music_duck && level && level < 0x60u) level += 0x20;
    return level;
}

// A warning a small speaker loses under the music: the song at half volume for
// this many frames. Notes and hits that start meanwhile start softer (song_env);
// the lead and the bass already sounding are turned down here, as the lead can
// hold one note for longer than a short cue lasts. Home themes play no song and
// are left alone.
void music_duck_for(u8 frames) BANKED {
    u8 vol, pace, fell;
    if (!(music_layers & LAYER_SONG) || !music_playing) return;
    if (frames <= music_duck) return;
    if (!music_duck) {
        music_duck = frames;
        if (NR32_REG & 0x60) NR32_REG = song_wave_level();
        // Half of what is left of the note: its envelope has fallen since.
        vol = lead_env >> 4;
        pace = lead_env & 7;
        fell = pace ? (u8)(lead_age / pace) : 0;
        if (vol > fell + 1u) {
            NR22_REG = (u8)(((u8)(vol - fell) >> 1 << 4) | (lead_env & 0x0F));
            NR23_REG = (u8)(lead_note & 0xFF);
            NR24_REG = (u8)(0x80 | (lead_note >> 8));
        }
        return;
    }
    music_duck = frames;
}

// Song-mode expressiveness state (Bank 48 code, 12 B WRAM): timed staccato
// gates on CH2/CH3 and delayed pitch-register vibrato on held CH2 lead notes.
static u8 song_lead_gate;
static u8 song_bass_gate;
static u8 song_vib_active;
static u8 song_vib_timer;
static u8 song_vib_phase;
static u16 song_vib_freq;
// v5 micro-phrasing & CH1 30Hz hardware chord arpeggio state.
static u8 song_lead_duty_timer;
static u8 song_lead_duty_target;
static u8 song_scoop_timer;
static u16 song_scoop_f1;
static u16 song_scoop_target;
static u8 song_arp_active;
static u8 song_arp_step;
static u8 song_arp_tick;
static u16 song_arp_freq[3];

// The vibrato is a constant depth in cents (#1617), about +/-15.5, so a
// high note no longer wavers wider than a low one. f = 131072 / (2048 - x),
// so a pitch step of c cents needs a register step proportional to
// (2048 - x). Note-on sets the half and full swing; each frame then walks
// the 12-step shape through this index table with no multiply.
static i8 song_vib_amp[5];               // 0, +half, +full, -half, -full
static const u8 song_vib_lfo[12] = {
    0, 1, 2, 2, 1, 0, 0, 3, 4, 4, 3, 0
};
static const u8 song_lead_pace[4] = { 0, 7, 5, 3 };
static const u8 song_lead_vol[8] = { 8, 9, 10, 11, 12, 13, 14, 15 };
static const u8 song_counter_vol[8] = { 5, 6, 7, 8, 9, 10, 11, 12 };

// d = 2048 - x. Full swing (9d + 512) >> 10 and half swing
// (9d + 1024) >> 11, about d/114: +/-2 and +/-1 at D5 (x = 1825), the
// median held lead note, which is exactly the old fixed depth.
static void song_vib_depth(u16 d) {
    d = (u16)(d * 9u);
    song_vib_amp[2] = (i8)((u16)(d + 512u) >> 10);
    song_vib_amp[1] = (i8)((u16)(d + 1024u) >> 11);
    song_vib_amp[4] = (i8)-song_vib_amp[2];
    song_vib_amp[3] = (i8)-song_vib_amp[1];
}

void music_song_expr_reset(void) BANKED {
    music_duck = lead_env = 0;
    song_lead_gate = 0;
    song_bass_gate = 0;
    song_vib_active = 0;
    song_vib_timer = 0;
    song_vib_phase = 0;
    song_lead_duty_timer = 0;
    song_scoop_timer = 0;
    song_arp_active = 0;
    song_arp_step = 0;
    song_arp_tick = 0;
}

void music_song_expr_frame(void) {
    i8 d;
    u16 f;
    if (music_duck) --music_duck;
    if (lead_age != 0xFF) ++lead_age;
    if (song_lead_gate) {
        if (--song_lead_gate == 0) {
            song_ch2_mute();
            song_vib_active = 0;
            song_lead_duty_timer = 0;
            song_scoop_timer = 0;
        }
    }
    if (song_lead_duty_timer) {
        if (--song_lead_duty_timer == 0) {
            NR21_REG = song_lead_duty_target;
        }
    }
    if (song_scoop_timer) {
        f = (--song_scoop_timer == 1) ? song_scoop_f1 : song_scoop_target;
        NR23_REG = (u8)(f & 0xFF);
        NR24_REG = (u8)((f >> 8) & 0x07);
    }
    if (song_arp_active && !sfx_music_ch1_clear()) song_arp_active = 0;
    if (song_arp_active) {
        if (--song_arp_tick == 0) {
            song_arp_tick = 2;
            if (++song_arp_step >= 3) song_arp_step = 0;
            f = song_arp_freq[song_arp_step];
            NR13_REG = (u8)(f & 0xFF);
            NR14_REG = (u8)((f >> 8) & 0x07);
        }
    }
    if (song_bass_gate) {
        if (--song_bass_gate == 0) {
            NR32_REG = 0x00;
        }
    }
    if (song_vib_active) {
        if (song_vib_timer) {
            song_vib_timer--;
        } else {
            d = song_vib_amp[song_vib_lfo[song_vib_phase]];
            if (++song_vib_phase >= 12) song_vib_phase = 0;
            f = (u16)(song_vib_freq + d);
            if (f > 2047u) f = (d < 0) ? 0u : 2047u;
            // Write pitch registers without bit 7 (no retrigger, no click).
            NR23_REG = (u8)(f & 0xFF);
            NR24_REG = (u8)((f >> 8) & 0x07);
        }
    }
}

void music_song_play_row(u8 lead, u8 counter, u8 bass, u8 drum) {
    u16 note;
    u8 piece, code, artic, duty, env, soft;
    // Pulse codes 70..125 play the same MIDI 36..91 with a softer attack.
    // Bit 7 remains independent, and bass and kit use their own formats.
    // The hit before the bass: a bar start's wave rewrite (song_wave_scale)
    // then cannot push the drum's APU write past the frame edge (#1557).
    piece = (u8)(drum & 0x7F);
    if (piece && piece <= DR_COUNT && sfx_music_ch4_clear()) {
        // #1557: the bar's gain scales the hit itself (drum_run); soft is
        // the take's own accent only.
        drum_soft = (drum & SONG_DRUM_SOFT) ? DRUM_SOFT : 0;
        drum_hit((u8)(piece - 1));
    }
    if ((music_layers & MUSIC_LAYER_HEART) && sfx_music_ch4_clear()) {
        // A long row is a sixteenth (Hexa's take); the others' are half that.
        u8 row = music_pattern_row;
        if (music_song_row_q12 >= 0x4000u) heart_step(row & 15, (u8)(piece - 1));
        else if (!(row & 1)) heart_step(row >> 1, (u8)(piece - 1));
    }
    code = (u8)(lead & SONG_NOTE_MASK);
    soft = code >= 70u && code <= 125u;
    if (soft) code -= 56u;
    artic = (u8)(lead & SONG_ARTIC);
    if (code != SONG_HOLD) {
        song_lead_gate = 0;
        song_vib_active = 0;
        song_lead_duty_timer = 0;
        song_scoop_timer = 0;
        if (code == SONG_REST || (u8)(code + 22) < SONG_PULSE_FLOOR) {
            song_ch2_mute();
        } else {
            u8 semi = (u8)(code + 22 - SONG_PULSE_FLOOR);
            note = song_freq(semi);
            if (music_song_styles) {
                duty = (u8)(music_song_style & 0xC0);
                env = music_song_exprs
                    ? (u8)(song_lead_vol[(music_song_expr >> 5) & 0x07] << 4)
                    : (u8)(music_song_voice[SONG_LEAD_ENV] & 0xF0);
                if (artic) {
                    // A detached note: a quicker decay and a cut just short
                    // of a 16th (5 frames at ~165 BPM), so it separates
                    // without turning into a blip.
                    env |= 0x03;
                    song_lead_gate = 5;
                } else {
                    if (music_song_exprs && (music_song_expr & 0x10)) {
                        // v4 long-sustain hold: pace 0 (no premature dead air) + vibrato.
                        env |= 0x00;
                        song_vib_freq = note;
                        song_vib_depth((u16)(2048u - note));
                        song_vib_timer = 11;
                        song_vib_phase = 0;
                        song_vib_active = 1;
                    } else {
                        env |= song_lead_pace[(music_song_style >> 2) & 0x03];
                        if (music_song_style & SONG_STYLE_VIB) {
                            song_vib_freq = note;
                            song_vib_depth((u16)(2048u - note));
                            song_vib_timer = 11;
                            song_vib_phase = 0;
                            song_vib_active = 1;
                        }
                    }
                }
            } else {
                duty = music_song_voice[SONG_LEAD_DUTY];
                env = music_song_voice[SONG_LEAD_ENV];
                if (artic) {
                    env = (u8)((env & 0xF0) | 0x02);
                    song_lead_gate = 3;
                }
            }
            if (music_song_fxs && (music_song_fx & 0x01) && duty != 0x00) {
                song_lead_duty_target = duty;
                duty = 0x00;
                song_lead_duty_timer = 2;
            }
            if (music_song_fxs && (music_song_fx & 0x02) && semi >= 2) {
                song_scoop_target = note;
                song_scoop_f1 = song_freq((u8)(semi - 1));
                note = song_freq((u8)(semi - 2));
                song_scoop_timer = 2;
            }
            NR21_REG = duty;
            if (soft && (env >> 4) > 2u) env -= 0x20;
            lead_env = song_env(env);
            lead_note = song_scoop_timer ? song_scoop_target : note;
            lead_age = 0;
            NR22_REG = lead_env;
            NR23_REG = (u8)(note & 0xFF);
            NR24_REG = (u8)(0x80 | (note >> 8));
        }
    }
    code = (u8)(counter & SONG_NOTE_MASK);
    soft = code >= 70u && code <= 125u;
    if (soft) code -= 56u;
    artic = (u8)(counter & SONG_ARTIC);
    // A carried note must return to its own pitch when the harmony changes.
    if (song_arp_active && song_arp_active != music_song_arp) {
        song_arp_active = 0;
        if (code == SONG_HOLD && sfx_music_ch1_clear()) {
            NR13_REG = (u8)song_arp_freq[0];
            NR14_REG = (u8)(song_arp_freq[0] >> 8);
        }
    }
    if (code != SONG_HOLD && sfx_music_ch1_clear()) {
        song_arp_active = 0;
        if (code == SONG_REST || (u8)(code + 22) < SONG_PULSE_FLOOR) {
            song_ch1_mute();
        } else {
            u8 csemi = (u8)(code + 22 - SONG_PULSE_FLOOR);
            note = song_freq(csemi);
            if (music_song_styles) {
                duty = (u8)((music_song_style & 0x30) << 2);
                env = music_song_exprs
                    ? (u8)(song_counter_vol[(music_song_expr >> 1) & 0x07] << 4)
                    : (u8)(music_song_voice[SONG_COUNTER_ENV] & 0xF0);
                if (artic) {
                    env |= (music_song_style & 0x02) ? 0x01 : 0x02;
                } else if (music_song_exprs && (music_song_expr & 0x01)) {
                    env |= 0x00;
                } else {
                    env |= 0x03;
                }
            } else {
                duty = music_song_voice[SONG_COUNTER_DUTY];
                env = music_song_voice[SONG_COUNTER_ENV];
                if (artic) env = (u8)((env & 0xF0) | 0x01);
            }
            if (music_song_arps && music_song_arp && !artic
                    && (!music_song_exprs || (music_song_expr & 1))) {
                u8 iv1 = (u8)(music_song_arp & 0x0F);
                u8 iv2 = (u8)((music_song_arp >> 4) & 0x0F);
                u8 s1 = (u8)(csemi + iv1);
                u8 s2 = (u8)(csemi + iv2);
                while (s1 > 55) s1 -= 12;
                while (s2 > 55) s2 -= 12;
                song_arp_freq[0] = note;
                song_arp_freq[1] = song_freq(s1);
                song_arp_freq[2] = song_freq(s2);
                song_arp_step = 0;
                song_arp_tick = 2;
                song_arp_active = music_song_arp;
            }
            NR10_REG = 0x00;
            NR11_REG = duty;
            if (soft && (env >> 4) > 3u) env -= 0x30;
            NR12_REG = song_env(env);
            NR13_REG = (u8)(note & 0xFF);
            NR14_REG = (u8)(0x80 | (note >> 8));
        }
    }
    code = (u8)(bass & SONG_NOTE_MASK);
    artic = (u8)(bass & SONG_ARTIC);
    if (code != SONG_HOLD) {
        song_bass_gate = 0;
        if (code == SONG_REST || (u8)(code + 22) < SONG_WAVE_FLOOR) {
            NR32_REG = 0x00;
        } else {
            note = song_freq((u8)(code + 22 - SONG_WAVE_FLOOR));
            if (song_wave_gain != music_song_gain) song_wave_scale();
            NR31_REG = 0x00;
            NR32_REG = song_wave_level();
            NR33_REG = (u8)(note & 0xFF);
            NR34_REG = (u8)(0x80 | (note >> 8));
            // Style songs: a 7-frame chug (~2/3 of an 8th at ~165 BPM).
            if (artic) song_bass_gate = music_song_styles ? 7 : 3;
        }
    }
}

void music_fx_voices(u8 lead, u8 boss) BANKED {
    play_harmony(lead);
    play_percussion(boss);
}

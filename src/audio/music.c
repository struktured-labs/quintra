#include <gb/gb.h>

#include "audio/music.h"
#include "audio/music_data.h"
#include "audio/music_director.h"
#include "audio/music_fx.h"
#include "audio/music_score.h"
#include "audio/music_song.h"
#include "audio/sfx.h"
#include "game/player.h"

// Long-form adaptive sequencer. CH2 and CH3 carry authored melody/bass while
// CH1 and CH4 add generated harmony/percussion whenever SFX have released
// them. Eight authored 16-row ideas are arranged through a unique 32-section
// form for every stage and boss. The reader switches score bank once per row
// and restores the gameplay bank before touching sound registers.

// Hardware frequency values. Pulse notes use x = 2048 - 131072/f; bass
// notes use x = 2048 - 65536/f. Entry order matches music_score.h.
static const u16 tone_freq[T_COUNT] = {
    0,0, // REST, HOLD (HOLD leaves CH2 untouched)
    1547,1575,1602,1627,1650,1673,1694,1714,1732,1750,1767,1783,
    1798,1812,1825,1837,1849,1860,1871,1881,1890,1899,1907,1915,
    1923,1930,1936,1943,1949,1954,1959,1964,
};

// Plain WRAM (#1528): a test starts a song by writing the song state and
// this flag, without a song in ROM.
u8 music_playing;
// Row timer. Exported so the walk-in ditty (#435) can hold the sequencer
// on its current row without a home-bank check here.
u8 music_frame_div;
u8 music_row;
u8 music_form_step;
u8 music_pattern_row;
static u8 frames_per_row;
static u8 phrase_rows;
u8 music_pulse_duty;
static u8 pulse_envelope;
static u8 wave_level;
static u8 accent_mask;
static u8 swing_amount;
static u8 current_row_frames;
// The track's scale (a 12-bit pitch-class mask). music_fx.c works out each
// chord tone from it on demand: a 36-byte chord table no longer fits in
// WRAM, which sits at the stack floor (#1433).
u16 music_scale;
u8 music_drum_timbre;
u8 music_drum_strong;
u8 music_drum_soft;
static u8 score_bank;
static u8 development_bank;
u8 music_active_bass;
// #1430: the current form byte's effect bits (FX_*); 0 outside a boss form.
u8 music_section_fx;
u8 music_motif;
u8 music_health_tier;
u8 music_threat_tier;
u8 music_context;
u8 music_power_tier;
u8 music_relic_tier;
u8 music_health_target;
u8 music_threat_target;
u8 music_context_target;
u8 music_power_target;
u8 music_relic_target;
static const u8 *cur_melody;
static const u8 *cur_bass;
static const u8 *cur_development_melody;
static const u8 *cur_development_bass;
static const u8 *cur_form;
u8 music_track_id;
u8 music_stage_number;
// #1283: two opt-in layers a track turns on after its selector (boss themes
// now; stage themes later). Bass drive bounces the bass an octave up on the
// off-beat eighth, a robot-master pulse. The frantic layer is the same song
// with the hero at MUSIC_FRANTIC_HP or less: a tempo step, a sixteenth-note
// arpeggio on CH1 and hi-hats on CH4. It is re-read every half bar, so it
// arrives and leaves (on a heal) on a beat, never restarting the song;
// music_layers & MUSIC_LAYER_FRANTIC reports it.
// One byte, because WRAM sits at the stack floor: the long-form flag and
// the two opt-in layers share it with the live frantic bit.
// LAYER_LONG, LAYER_FRANTIC_OK and LAYER_DRIVE live in music_fx.h, which
// plays the per-row harmony and percussion.
u8 music_layers;

// Song mode (#1528, music_song.h): a converted take's rows. The accumulator
// counts frames in 4.12, so a take keeps its own tempo between whole frames a
// row and drifts under 5 ms over a two-minute song.
u8 music_song_bank;
const u8 *music_song_rows;
const u8 *music_song_ptr;
u16 music_song_row;
u16 music_song_count;
u16 music_song_loop;
u16 music_song_row_q12;
u16 music_song_acc;
u8 music_song_voice[SONG_VOICE_COUNT];
const u8 *music_song_gains;
u8 music_song_gain;
u8 music_song_bar_shift;
const u8 *music_song_styles;
u8 music_song_style;
const u8 *music_song_exprs;
u8 music_song_expr;
const u8 *music_song_arps;
u8 music_song_arp;
const u8 *music_song_fxs;
u8 music_song_fx;

// The one part of song mode the home bank must run: read under the song's
// bank (switchable-bank code cannot switch banks). music_song.c does the
// rest.
u8 music_song_cur[SONG_LANES];

void music_song_read4(const u8 *src, u8 *dst) {
    u8 previous_bank = CURRENT_BANK;
    if (music_song_bank) SWITCH_ROM(music_song_bank);
    dst[0] = src[0];
    dst[1] = src[1];
    dst[2] = src[2];
    dst[3] = src[3];
    SWITCH_ROM(previous_bank);
}

// A song's counter-line holds on CH1 with no decay (#1528), and a form
// theme writes CH1 only at its next harmony note, so leaving a song
// mid-note held that note on for up to half a second (a den exit, #1530).
// Cut it when a song gives way, unless an SFX has CH1.
static void song_release_ch1(void) {
    if (!(music_layers & LAYER_SONG) || !sfx_music_ch1_clear()) return;
    // Volume 0 with the DAC on (#1618, as #1603): 0x00 would switch the DAC
    // off, a step to the analog midpoint heard as a pop.
    NR12_REG = SONG_SILENT_ENV;
    NR14_REG = 0x80;
}

void music_select_variant(const music_variant_t *v, const u8 *form,
    const u8 *development_melody, const u8 *development_bass,
    u8 bank, u8 development_score_bank, u8 id) BANKED {
    u8 previous_bank = CURRENT_BANK;
    u16 scale;
    song_release_ch1();
    // Cold scores may own both their A and B phrases in a bank other than
    // the core stage tables. Read the descriptor under its declared bank;
    // its pointed-to score bytes remain lazy and are switched per row.
    if (bank && bank != previous_bank) SWITCH_ROM(bank);
    cur_melody = v->melody;
    cur_bass = v->bass;
    frames_per_row = v->tempo;
    music_pulse_duty = v->duty;
    pulse_envelope = v->envelope;
    wave_level = v->wave;
    accent_mask = v->accent;
    swing_amount = v->swing;
    current_row_frames = frames_per_row + swing_amount;
    scale = v->scale;
    music_drum_timbre = v->drum_timbre;
    music_drum_strong = v->drum_strong;
    music_drum_soft = v->drum_soft;
    if (bank && bank != previous_bank) SWITCH_ROM(previous_bank);
    music_scale = scale;
    score_bank = bank;
    development_bank = development_score_bank;
    cur_form = form;
    cur_development_melody = development_melody;
    cur_development_bass = development_bass;
    music_layers = LAYER_LONG;
    music_track_id = id;
    music_playing = 1;
    music_frame_div = 0;
    music_row = 0;
    music_form_step = 0;
    music_pattern_row = 0;
    music_active_bass = T_REST;
    music_motif = 0;
    music_section_fx = 0;
    music_health_tier = music_health_target = 0;
    music_threat_tier = music_threat_target = 1;
    music_context = music_context_target = MUSIC_CONTEXT_EXPLORE;
    music_power_tier = music_power_target = 0;
    music_relic_tier = music_relic_target = 0;
}

void music_play_stage(void) {
    u8 stage = music_stage_number;
    music_variant_t variant;
    while (stage >= MUSIC_STAGE_COUNT) stage -= MUSIC_STAGE_COUNT;
    music_read_variant(stage, 0, &variant);
    music_load_wave(variant.wave_shape);
    music_select_variant(&variant, stage_forms[stage],
        stage_development_melody[stage], stage_development_bass[stage],
        BANK(music_stage_score), BANK(music_development_score), stage);
}

void music_play_boss(void) {
    u8 stage = music_stage_number;
    music_variant_t variant;
    while (stage >= MUSIC_STAGE_COUNT) stage -= MUSIC_STAGE_COUNT;
    // #1528: a Colossus with a converted take plays it whole.
    if (music_song_select((u8)(MUSIC_BOSS_BASE + stage))) return;
    music_read_variant(stage, 1, &variant);
    music_load_wave(variant.wave_shape);
    music_select_variant(&variant, boss_forms[stage],
        boss_development_melody[stage], boss_development_bass[stage],
        BANK(music_boss_score), BANK(music_development_score),
        (u8)(MUSIC_BOSS_BASE + stage));
    music_layers |= LAYER_FRANTIC_OK | LAYER_DRIVE;
}

static void select_home_theme(const u8 *melody_data, const u8 *bass_data,
    u8 tempo, u8 duty, u8 envelope, u8 wave, u8 id) {
    song_release_ch1();
    music_load_wave(id == MUSIC_GAMEOVER ? 4 : 1);
    cur_melody = melody_data;
    cur_bass = bass_data;
    frames_per_row = tempo;
    music_pulse_duty = duty;
    pulse_envelope = envelope;
    wave_level = wave;
    accent_mask = 0x11;
    swing_amount = 0;
    current_row_frames = frames_per_row;
    score_bank = BANK(music_development_score);
    phrase_rows = 32;
    music_drum_timbre = 0x35;
    music_drum_strong = 0x11;
    music_drum_soft = 0x44;
    music_layers = 0;
    music_track_id = id;
    music_playing = 1;
    music_frame_div = 0;
    music_row = 0;
    music_form_step = 0;
    music_pattern_row = 0;
    music_active_bass = T_REST;
    music_motif = 0;
    music_section_fx = 0;
}

void music_play_title(void) {
    select_home_theme(title_melody, title_bass, 10, 0x80, 0x63, 0x40,
        MUSIC_TITLE);
}

void music_play_victory(void) {
    song_release_ch1();
    // The victorious cadence borrows the Golden Temple development bass.
    music_load_wave(3);
    cur_melody = victory_melody;
    cur_bass = stage_development_bass[6];
    frames_per_row = 6;
    music_pulse_duty = 0x80; pulse_envelope = 0x83; wave_level = 0x40;
    accent_mask = 0x55;
    swing_amount = 0;
    current_row_frames = frames_per_row;
    score_bank = BANK(music_development_score);
    phrase_rows = 32;
    music_layers = 0;
    music_track_id = MUSIC_VICTORY;
    music_playing = 1; music_frame_div = 0; music_row = 0;
    music_form_step = 0; music_pattern_row = 0;
    music_active_bass = T_REST;
    music_motif = 0;
    music_section_fx = 0;
}

void music_play_gameover(void) {
    select_home_theme(gameover_melody, title_bass, 12, 0xC0, 0x52, 0x20,
        MUSIC_GAMEOVER);
}

void music_stop(void) {
    song_release_ch1();
    music_playing = 0;
    music_track_id = MUSIC_STOPPED;
    // Silence CH2 and CH3 with their DACs on (#1618): volume 0 plus a
    // retrigger, and the wave's output level 0. Every wave-RAM writer
    // stops CH3 itself before it writes.
    NR22_REG = SONG_SILENT_ENV; NR24_REG = 0x80;
    NR32_REG = 0x00;
}

static u8 adaptive_lead_envelope(void) {
    u8 envelope = music_mix_lead_envelope;
    if ((accent_mask & (u8)(1u << (music_pattern_row & 0x07)))
        && (envelope & 0xF0) < 0xF0) envelope += 0x10;
    return envelope;
}

void music_tick(void) {
    u8 note_code;
    u8 bass_code = T_REST;
    u8 source_row;
    u8 boss;
    u8 read_bank;
    const u8 *melody_data;
    const u8 *bass_data;
    u16 note;
    if (!music_playing) return;
    if (music_drum_hold) music_fx_drum_frame();   // #1456: a hit's next frame
    if (music_layers & LAYER_SONG) {
        music_song_frame();
        return;
    }
    if (++music_frame_div < current_row_frames) {
        if (music_section_fx & FX_TAP)
            music_fx_tap(0, music_layers & MUSIC_LAYER_FRANTIC);
        return;
    }
    music_frame_div = 0;

    // Sample live room state and cache the whole 16-row arrangement in one
    // cold-bank crossing. Every row below then consumes only WRAM values.
    if ((music_layers & LAYER_LONG) && music_pattern_row == 0) {
        u8 boss_track = MUSIC_IS_BOSS(music_track_id);
        music_adaptive_prepare_section(pulse_envelope, wave_level,
            music_form_step, boss_track);
    }

    if ((music_layers & LAYER_LONG) && (music_pattern_row & 0x07) == 0) {
        music_layers &= (u8)~MUSIC_LAYER_FRANTIC;
        if ((music_layers & LAYER_FRANTIC_OK) && player.hp
            && player.hp <= MUSIC_FRANTIC_HP)
            music_layers |= MUSIC_LAYER_FRANTIC;
    }

    if ((music_layers & LAYER_LONG) && music_pattern_row == 0) {
        u8 previous_bank = CURRENT_BANK;
        SWITCH_ROM(development_bank);
        music_section_fx = cur_form[music_form_step];
        SWITCH_ROM(previous_bank);
        music_motif = music_section_fx & FX_MOTIF;
        music_section_fx &= (u8)~FX_MOTIF;
        // #1501: a miniboss fight plays the stage theme as a boss theme does:
        // CH1 taps the chord, the kit drums dense. Not over the intro or
        // the bridge, which stay bare; a stage form has no FX bits of its own.
        if (music_context == MUSIC_CONTEXT_MINIBOSS && music_form_step >= 2
            && music_form_step != 12)
            music_section_fx |= FX_TAP | FX_DENSE;
    }
    // #1430: at two hearts a doubled section taps instead, and a heal puts
    // the doubling back, on the half bar like the rest of the frantic layer.
    // An authored section is never both (music_compose.py rejects it).
    if ((music_section_fx & FX_DOUBLE) && (music_pattern_row & 0x07) == 0) {
        if (music_layers & MUSIC_LAYER_FRANTIC) music_section_fx |= FX_TAP;
        else music_section_fx &= (u8)~FX_TAP;
    }

    if (music_layers & LAYER_LONG) {
        if (music_motif >= 4) {
            source_row = (u8)(((music_motif - 4) << 4) | music_pattern_row);
            melody_data = cur_development_melody;
            bass_data = cur_development_bass;
            read_bank = development_bank;
        } else {
            source_row = (u8)((music_motif << 4) | music_pattern_row);
            melody_data = cur_melody;
            bass_data = cur_bass;
            read_bank = score_bank;
        }
    } else {
        source_row = music_row;
        melody_data = cur_melody;
        bass_data = cur_bass;
        read_bank = score_bank;
    }

    if (read_bank) {
        u8 previous_bank = CURRENT_BANK;
        SWITCH_ROM(read_bank);
        note_code = melody_data[source_row];
        if ((source_row & 0x03) == 0) bass_code = bass_data[source_row >> 2];
        SWITCH_ROM(previous_bank);
    } else {
        note_code = melody_data[source_row];
        if ((source_row & 0x03) == 0) bass_code = bass_data[source_row >> 2];
    }

    if ((source_row & 0x03) == 0) music_active_bass = bass_code;
    boss = (music_layers & LAYER_LONG) && MUSIC_IS_BOSS(music_track_id);

    if (music_section_fx) note_code = music_fx_lift_lead(note_code);
    // A tapping section sweeps its chord on CH1 (music_fx.c) under the
    // lead, which stays on CH2 with the director's rising volume.
    if (music_section_fx & FX_TAP)
        music_fx_tap(music_pattern_row == 0, music_layers & MUSIC_LAYER_FRANTIC);
    note = tone_freq[note_code < T_COUNT ? note_code : T_REST];
    if (note_code == T_HOLD) {
        // A tie consumes its score row but deliberately preserves CH2's
        // oscillator and envelope; this is what makes authored durations
        // audible rather than retriggering every eighth-note pulse.
    } else if (note != 0) {
        // B/development sections change the lead's pulse shape; the opening
        // and final return retain the track's identifying timbre.
        NR21_REG = (music_form_step >= 8 && music_form_step < 24) ?
            (music_pulse_duty ^ 0x40) : music_pulse_duty;
        NR22_REG = (music_layers & LAYER_LONG) ? adaptive_lead_envelope() : pulse_envelope;
        NR23_REG = (u8)(note & 0xFF);
        NR24_REG = (u8)(0x80 | (note >> 8));
    } else {
        // Real rests stop the prior pluck; without this every sparse score
        // smeared into the same drone even though its note table said REST.
        // Volume 0 with the DAC on, retriggered to load it (#1618): 0x00
        // switched the DAC off, a pop on every rest.
        NR22_REG = SONG_SILENT_ENV;
        NR24_REG = 0x80;
    }

    if ((source_row & 0x03) == 0) {
        u16 bass;
        if (music_section_fx) bass_code = music_fx_lift_bass(bass_code);
        bass = tone_freq[bass_code < T_COUNT ? bass_code : T_REST];
        if (bass != 0) {
            NR31_REG = 0x00;
            NR32_REG = (music_layers & LAYER_LONG) ? music_mix_wave_level : wave_level;
            NR33_REG = (u8)(bass & 0xFF);
            NR34_REG = (u8)(0x80 | (bass >> 8));
        } else {
            NR32_REG = 0x00;
        }
    } else if ((music_layers & LAYER_DRIVE) && (source_row & 0x03) == 2
        && music_active_bass >= T_C3 && music_active_bass <= T_B3) {
        // The pulse table read on the wave channel sounds an octave below
        // its pulse pitch: T_C5's entry is C4, an octave over T_C3.
        u16 bass = tone_freq[(u8)(music_active_bass - T_C3 + T_C5
            + (music_section_fx >> 6))];
        NR33_REG = (u8)(bass & 0xFF);
        NR34_REG = (u8)(0x80 | (bass >> 8));
    }

    if (music_layers & LAYER_LONG) {
        music_fx_voices(note_code, boss);
        music_pattern_row++;
        if (music_pattern_row >= 16) {
            music_pattern_row = 0;
            music_form_step++;
            if (music_form_step >= MUSIC_FORM_SECTIONS) music_form_step = 0;
        }
        // Compute timing once per score row instead of spending this branch
        // on every video frame. Long/short pairs retain the same total time;
        // the exposed bridge temporarily returns to a straight pulse.
        current_row_frames = frames_per_row;
        if ((music_layers & MUSIC_LAYER_FRANTIC) && frames_per_row > 4) {
            current_row_frames = frames_per_row - 1;   // the tempo step
        } else if (swing_amount && music_form_step != 12) {
            if (music_pattern_row & 0x01)
                current_row_frames -= swing_amount;
            else
                current_row_frames += swing_amount;
        }
        music_row++; // 8-bit position telemetry; form_step proves full loop
    } else {
        music_fx_home_drums();          // #1501: title, game over, victory
        music_row++;
        if (music_row >= phrase_rows) music_row = 0;
    }
}

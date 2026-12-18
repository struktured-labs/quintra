#pragma bank 38   /* off bank 11 for headroom (#1019); off bank 40 for the line cap (#1202) */

#include <gb/gb.h>

#include "audio/music.h"
#include "audio/music_song.h"
#include "audio/music_data.h"
#include "audio/music_fx.h"
#include "audio/music_score.h"

BANKREF(music_riftwild_score)
BANKREF_EXTERN(music_riftwild_score)

// The Unbound Road — Riftwild's long-form A-minor expedition score. Its
// opening A-C-E-C / B-G-A contour is the title oath heard in motion: the
// sparse menu call becomes a confident walking phrase, then opens into wind,
// horizon, ruins, and a final homeward restatement. This makes the overworld
// immediately part of Quintra's identity without looping the title screen.
static const u8 riftwild_melody[64] = {
    T_A5,T_HOLD,T_C6,T_HOLD, T_E6,T_HOLD,T_C6,T_HOLD,
    T_B5,T_HOLD,T_G5,T_HOLD, T_A5,T_HOLD,T_REST,T_REST,
    T_E5,T_A5,T_C6,T_E6, T_D6,T_C6,T_A5,T_G5,
    T_E5,T_G5,T_A5,T_C6, T_B5,T_G5,T_E5,T_REST,
    T_A5,T_HOLD,T_E6,T_D6, T_C6,T_A5,T_G5,T_E5,
    T_D5,T_E5,T_G5,T_A5, T_C6,T_B5,T_A5,T_REST,
    T_C6,T_HOLD,T_E6,T_HOLD, T_D6,T_C6,T_A5,T_REST,
    T_G5,T_A5,T_C6,T_B5, T_G5,T_E5,T_A5,T_REST,
};

static const u8 riftwild_bass[16] = {
    T_A3,T_A3,T_G3,T_G3, T_C3,T_C3,T_D3,T_A3,
    T_A3,T_E3,T_G3,T_D3, T_C3,T_G3,T_E3,T_A3,
};

static const u8 riftwild_development_melody[64] = {
    T_A5,T_HOLD,T_HOLD,T_REST, T_E5,T_HOLD,T_REST,T_REST,
    T_C6,T_HOLD,T_B5,T_REST, T_A5,T_HOLD,T_REST,T_REST,
    T_E5,T_HOLD,T_G5,T_HOLD, T_A5,T_HOLD,T_REST,T_REST,
    T_D5,T_HOLD,T_E5,T_HOLD, T_A5,T_HOLD,T_HOLD,T_REST,
    T_D5,T_A5,T_C6,T_D6, T_E6,T_C6,T_A5,T_G5,
    T_E5,T_D5,T_E5,T_G5, T_A5,T_C6,T_B5,T_REST,
    // Climactic, exact title-oath restatement. The denser marching mix below
    // turns the menu's lonely call into a horizon-sized answer.
    T_A5,T_REST,T_C6,T_REST, T_E6,T_REST,T_C6,T_REST,
    T_B5,T_REST,T_G5,T_REST, T_A5,T_HOLD,T_REST,T_REST,
};

static const u8 riftwild_development_bass[16] = {
    T_REST,T_REST,T_REST,T_REST, T_REST,T_REST,T_REST,T_REST,
    T_E3,T_G3,T_D3,T_A3, T_C3,T_D3,T_E3,T_A3,
};

static const u8 riftwild_form[MUSIC_FORM_SECTIONS] = {
    0,0,1,0, 2,1,3,0, 6,1,7,2, 6,3,7,3,
    4,5,4,5, 4,5,2,6, 3,7,2,6, 3,1,0,0,
};

static const music_variant_t riftwild_music = {
    riftwild_melody, riftwild_bass,
    // Hollow-organ wave, firmer lead, and a processional kick under a plain
    // backbeat (#1456: the old lattice hit every eighth) give the road epic
    // weight while the form still opens
    // sparsely (the sequencer withholds drums for its first two sections).
    8, 0x80, 0x93, 0x20, 4, 0xD5, 1, 0x05AD, 0x2D, 0x19, 0x44,
};

// The Road Unremembered — the title oath survives, but its answer falls into
// E/F semitone tension and the bass refuses the Waking cadence. Lower lead,
// hollow wave, slower pulse and a broken drum lattice make Hollow Riftwild a
// separate place while keeping the game's central motif unmistakable.
static const u8 hollow_melody[64] = {
    T_A5,T_HOLD,T_C6,T_HOLD, T_E6,T_HOLD,T_C6,T_HOLD,
    T_F5,T_HOLD,T_E5,T_HOLD, T_D5,T_C5,T_C5,T_REST,
    T_E5,T_F5,T_A5,T_G5, T_E5,T_D5,T_C5,T_C5,
    T_F5,T_E5,T_C5,T_D5, T_C5,T_HOLD,T_REST,T_REST,
    T_C5,T_C5,T_E5,T_F5, T_E5,T_C5,T_D5,T_C5,
    T_F5,T_HOLD,T_D5,T_C5, T_D5,T_C5,T_E5,T_REST,
    T_C5,T_E5,T_F5,T_E5, T_D5,T_C5,T_C5,T_REST,
    T_F5,T_E5,T_D5,T_C5, T_D5,T_C5,T_REST,T_REST,
};

static const u8 hollow_bass[16] = {
    T_A3,T_A3,T_F3,T_E3, T_D3,T_C3,T_F3,T_E3,
    T_A3,T_F3,T_D3,T_E3, T_C3,T_F3,T_E3,T_A3,
};

static const u8 hollow_development_melody[64] = {
    T_E5,T_HOLD,T_HOLD,T_REST, T_C5,T_HOLD,T_REST,T_REST,
    T_F5,T_HOLD,T_E5,T_REST, T_C5,T_HOLD,T_REST,T_REST,
    T_C5,T_HOLD,T_F5,T_HOLD, T_E5,T_HOLD,T_REST,T_REST,
    T_D5,T_HOLD,T_C5,T_HOLD, T_E5,T_HOLD,T_HOLD,T_REST,
    T_C5,T_D5,T_F5,T_E5, T_C5,T_C5,T_D5,T_REST,
    T_F5,T_E5,T_D5,T_C5, T_D5,T_C5,T_E5,T_REST,
    T_A5,T_REST,T_C6,T_REST, T_E6,T_REST,T_C6,T_REST,
    T_F5,T_REST,T_E5,T_REST, T_D5,T_C5,T_C5,T_REST,
};

static const u8 hollow_development_bass[16] = {
    T_REST,T_REST,T_REST,T_REST, T_REST,T_REST,T_REST,T_REST,
    T_F3,T_D3,T_C3,T_E3, T_A3,T_F3,T_E3,T_A3,
};

static const u8 hollow_form[MUSIC_FORM_SECTIONS] = {
    0,0,2,1, 3,2,1,0, 6,3,7,2, 6,1,7,3,
    4,5,4,5, 4,5,2,6, 3,7,2,6, 2,1,0,0,
};

static const music_variant_t hollow_music = {
    hollow_melody, hollow_bass,
    // #1501: its own kit, a dark snare, a boom kick and tom runs (it had
    // the default kit byte).
    10, 0xC0, 0x72, 0x40, 4, 0x91, 2, 0x05AB, 0x1F, 0x91, 0x44,
};

// The hidden-den theme (#279), now the Riftwild secret dungeon's own Suno
// original (#1530, song 51721a2c, 121 s, F# Dorian, 129 bpm). PROVISIONAL:
// cut by the current #1509 converter, so only 8 of its 65 bars are here,
// the opening (bars 0-3) and the late climax (bars 56-59), in the take's own
// key (no stage remap) and octave-folded into the engine's ranges. It is
// re-converted at full length when #1528's linear song mode lands (#1530).
static const u8 den_melody[64] = {
    T_FS5,T_HOLD,T_CS5,T_FS5,T_CS5,T_HOLD,T_CS5,T_HOLD,
    T_FS5,T_HOLD,T_DS6,T_DS6,T_B5,T_REST,T_B5,T_CS6,
    T_FS5,T_B5,T_FS5,T_B5,T_REST,T_FS5,T_FS5,T_CS6,
    T_A5,T_FS5,T_A5,T_FS5,T_F5,T_GS5,T_B5,T_HOLD,
    T_CS5,T_HOLD,T_FS5,T_FS5,T_CS6,T_CS5,T_A5,T_FS5,
    T_DS6,T_FS5,T_FS5,T_DS6,T_FS5,T_DS6,T_FS5,T_HOLD,
    T_A5,T_HOLD,T_A5,T_A5,T_CS6,T_HOLD,T_A5,T_FS5,
    T_A5,T_CS5,T_FS5,T_A5,T_F5,T_REST,T_GS5,T_REST,
};

static const u8 den_bass[16] = {
    T_FS3,T_FS3,T_FS3,T_FS3,
    T_FS3,T_FS3,T_FS3,T_FS3,
    T_FS3,T_FS3,T_FS3,T_FS3,
    T_FS3,T_FS3,T_FS3,T_G3,
};

static const u8 den_development_melody[64] = {
    T_GS5,T_CS5,T_CS6,T_HOLD,T_GS5,T_B5,T_CS6,T_GS5,
    T_CS6,T_CS6,T_GS5,T_CS6,T_CS6,T_GS5,T_GS5,T_B5,
    T_GS5,T_CS6,T_DS6,T_HOLD,T_GS5,T_B5,T_GS5,T_GS5,
    T_CS6,T_CS6,T_REST,T_CS6,T_B5,T_B5,T_HOLD,T_CS6,
    T_GS5,T_CS5,T_GS5,T_REST,T_GS5,T_CS5,T_GS5,T_GS5,
    T_GS5,T_CS6,T_GS5,T_CS6,T_CS6,T_E5,T_GS5,T_REST,
    T_GS5,T_FS5,T_B5,T_HOLD,T_REST,T_B5,T_REST,T_CS6,
    T_CS6,T_GS5,T_E5,T_B5,T_E5,T_B5,T_HOLD,T_FS5,
};

static const u8 den_development_bass[16] = {
    T_CS3,T_CS3,T_CS3,T_CS3,
    T_CS3,T_CS3,T_CS3,T_B3,
    T_CS3,T_CS3,T_CS3,T_CS3,
    T_CS3,T_CS3,T_CS3,T_G3,
};

// Step 12 is the sequencer's exposed bridge (bass out, lead three steps
// down). #279's form is kept for the provisional cut (#1530): its
// development bars (4-7) are now the take's late climax, bars 56-59.
static const u8 den_form[MUSIC_FORM_SECTIONS] = {
    0,1,4,0, 2,1,3,0, 5,2,7,3, 6,1,2,3,
    4,5,4,5, 2,6,7,3, 0,1,4,5, 6,7,3,0,
};

static const music_variant_t den_music = {
    den_melody, den_bass,
    // 7 frames a row is the take's 129 bpm (6.96). A thin quarter-duty lead
    // that fades and a half-level glass bell keep the den enclosed. Scale:
    // F# Dorian (F# G# A B C# D# E), the take's own, 92% of its note time.
    // #1501/#1503: the kit is a dark snare, a boom kick and a snare roll;
    // the groove stays this hush (the open-hat bit is dropped).
    7, 0x40, 0x72, 0x40, 3, 0x11, 0, 0x0B5A, 0x0F, 0x01, 0x10,
};

void music_play_riftwild(void) BANKED {
    music_load_wave(riftwild_music.wave_shape);
    music_select_variant(&riftwild_music, riftwild_form,
        riftwild_development_melody, riftwild_development_bass,
        BANK(music_riftwild_score), BANK(music_riftwild_score),
        MUSIC_RIFTWILD);
}

void music_play_hollow_riftwild(void) BANKED {
    music_load_wave(hollow_music.wave_shape);
    music_select_variant(&hollow_music, hollow_form,
        hollow_development_melody, hollow_development_bass,
        BANK(music_riftwild_score), BANK(music_riftwild_score),
        MUSIC_HOLLOW_RIFTWILD);
}

void music_play_riftwild_den(void) BANKED {
    // #1530: the den's Suno take whole, in song mode (#1528); this
    // provisional 8-bar cut plays only without it.
    // A field theme: no low-HP tempo step, as the form version
    // never opts in (LAYER_FRANTIC_OK is a boss's).
    if (music_song_select(MUSIC_RIFTWILD_DEN)) {
        music_layers &= (u8)~LAYER_FRANTIC_OK;
        return;
    }
    music_load_wave(den_music.wave_shape);
    music_select_variant(&den_music, den_form,
        den_development_melody, den_development_bass,
        BANK(music_riftwild_score), BANK(music_riftwild_score),
        MUSIC_RIFTWILD_DEN);
}

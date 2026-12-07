#pragma bank 32

#include <gb/gb.h>

#include "audio/music.h"
#include "audio/music_data.h"
#include "audio/music_score.h"

BANKREF(music_den_score)
BANKREF_EXTERN(music_den_score)

// Beneath the Stone — the Riftwild hidden dens (#279). The Unbound Road's
// title oath (A-C-E-C / B-G-A) heard from underground: the same notes, but
// spaced by silence as if echoing down a stair, a glass-bell wave for
// dripping stone, a thin far-off lead and a slow, almost drumless pulse.
// One shared theme for all three dens, so finding any of them sounds like
// the same secret place; leaving restores the region's own road.
static const u8 den_melody[64] = {
    // A: the oath, one note per breath.
    T_A5,T_HOLD,T_REST,T_REST, T_C6,T_HOLD,T_REST,T_REST,
    T_E6,T_HOLD,T_HOLD,T_REST, T_C6,T_REST,T_REST,T_REST,
    // B: its answer sinks instead of resolving.
    T_B5,T_HOLD,T_REST,T_REST, T_G5,T_HOLD,T_REST,T_REST,
    T_A5,T_HOLD,T_HOLD,T_HOLD, T_REST,T_REST,T_REST,T_REST,
    // C: careful steps through a low passage.
    T_E5,T_REST,T_A5,T_REST, T_C6,T_REST,T_B5,T_REST,
    T_A5,T_REST,T_E5,T_REST, T_F5,T_HOLD,T_E5,T_REST,
    // D: two drips from the ceiling, then home to A.
    T_REST,T_REST,T_E6,T_REST, T_REST,T_REST,T_REST,T_REST,
    T_D6,T_REST,T_C6,T_REST, T_A5,T_HOLD,T_HOLD,T_REST,
};

static const u8 den_bass[16] = {
    T_A3,T_A3,T_F3,T_E3, T_A3,T_A3,T_G3,T_E3,
    T_F3,T_F3,T_C3,T_E3, T_A3,T_E3,T_A3,T_A3,
};

static const u8 den_development_melody[64] = {
    // E: only drips.
    T_REST,T_REST,T_REST,T_REST, T_A5,T_REST,T_REST,T_REST,
    T_REST,T_REST,T_E6,T_REST, T_REST,T_REST,T_REST,T_REST,
    // F: a slow descent through the dark.
    T_C5,T_HOLD,T_E5,T_HOLD, T_A5,T_HOLD,T_G5,T_HOLD,
    T_F5,T_HOLD,T_E5,T_HOLD, T_D5,T_HOLD,T_E5,T_REST,
    // G: the full oath, close at last (the den's heart).
    T_A5,T_C6,T_E6,T_C6, T_B5,T_G5,T_A5,T_REST,
    T_E5,T_G5,T_A5,T_C6, T_B5,T_HOLD,T_REST,T_REST,
    // H: back up the stair.
    T_F5,T_HOLD,T_E5,T_HOLD, T_D5,T_HOLD,T_C5,T_HOLD,
    T_E5,T_HOLD,T_HOLD,T_HOLD, T_A5,T_HOLD,T_REST,T_REST,
};

static const u8 den_development_bass[16] = {
    T_REST,T_REST,T_REST,T_REST, T_REST,T_REST,T_REST,T_REST,
    T_F3,T_E3,T_D3,T_E3, T_A3,T_F3,T_E3,T_A3,
};

// Opens straight on the oath, so the stair's reveal lands at once; the
// drip-only section E comes later, as a breath between statements.
static const u8 den_form[MUSIC_FORM_SECTIONS] = {
    0,1,2,3, 4,0,1,5, 2,3,6,7, 4,0,1,4,
    5,2,3,1, 6,7,4,0, 1,2,3,5, 6,7,0,1,
};

static const music_variant_t den_music = {
    den_melody, den_bass,
    // Slow tempo, thin 12.5% lead at a soft short envelope, full-level
    // glass-bell bass, A minor, and a sparse soft drum lattice.
    11, 0x00, 0x82, 0x20, 3, 0x41, 0, 0x05AD, 0x56, 0x81, 0x00,
};

void music_play_riftwild_den(void) BANKED {
    music_load_wave(den_music.wave_shape);
    music_select_variant(&den_music, den_form,
        den_development_melody, den_development_bass,
        BANK(music_den_score), BANK(music_den_score),
        MUSIC_RIFTWILD_DEN);
}

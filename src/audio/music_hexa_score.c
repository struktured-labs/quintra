#pragma bank 50   /* a cold bank with room (#1529) */

#include <gb/gb.h>

#include "audio/music.h"
#include "audio/music_song.h"
#include "audio/music_data.h"
#include "audio/music_fx.h"
#include "audio/music_score.h"

BANKREF(music_hexa_score)
BANKREF_EXTERN(music_hexa_score)

// Hexa Dragmar's own theme (#1529): Carmelo's Suno original for the final
// boss (63.3 s, B Aeolian, 187.46 bpm), in place of the Crystal Colossus
// theme the sanctum borrowed (bosses_beaten is 9 there).
// PROVISIONAL: cut by the current #1509 converter, so only 8 of its
// 49 bars are here, the densest four of the first half (bars 13-16) and of
// the last 40% (bars 35-38), in the take's own key (no stage remap) and
// octave-folded into the engine's ranges. It is re-converted at full length
// when #1528's linear song mode lands.
static const u8 hexa_melody[64] = {
    T_B5,T_HOLD,T_FS5,T_DS6,T_B5,T_HOLD,T_B5,T_B5,
    T_B5,T_B5,T_B5,T_HOLD,T_FS5,T_A5,T_A5,T_HOLD,
    T_B5,T_HOLD,T_B5,T_B5,T_B5,T_HOLD,T_HOLD,T_B5,
    T_HOLD,T_HOLD,T_B5,T_DS6,T_B5,T_HOLD,T_B5,T_HOLD,
    T_B5,T_HOLD,T_FS5,T_B5,T_B5,T_HOLD,T_B5,T_HOLD,
    T_A5,T_HOLD,T_B5,T_HOLD,T_G5,T_E6,T_B5,T_HOLD,
    T_B5,T_HOLD,T_D6,T_FS5,T_B5,T_HOLD,T_FS5,T_B5,
    T_G5,T_B5,T_FS5,T_B5,T_E5,T_HOLD,T_B5,T_HOLD,
};

static const u8 hexa_bass[16] = {
    T_B3,T_B3,T_B3,T_FS3,
    T_A3,T_B3,T_B3,T_B3,
    T_B3,T_B3,T_B3,T_C3,
    T_C3,T_B3,T_B3,T_B3,
};

static const u8 hexa_development_melody[64] = {
    T_CS6,T_CS5,T_HOLD,T_CS5,T_HOLD,T_FS5,T_CS6,T_HOLD,
    T_REST,T_CS5,T_HOLD,T_REST,T_REST,T_REST,T_REST,T_REST,
    T_B5,T_HOLD,T_REST,T_FS5,T_A5,T_B5,T_A5,T_B5,
    T_A5,T_B5,T_A5,T_FS5,T_HOLD,T_B5,T_B5,T_B5,
    T_B5,T_B5,T_GS5,T_HOLD,T_B5,T_FS5,T_A5,T_FS5,
    T_HOLD,T_B5,T_HOLD,T_REST,T_REST,T_REST,T_D5,T_HOLD,
    T_DS6,T_HOLD,T_FS5,T_B5,T_DS6,T_HOLD,T_FS5,T_B5,
    T_CS6,T_A5,T_HOLD,T_A5,T_HOLD,T_B5,T_D6,T_HOLD,
};

static const u8 hexa_development_bass[16] = {
    T_FS3,T_FS3,T_F3,T_FS3,
    T_FS3,T_B3,T_B3,T_B3,
    T_B3,T_B3,T_B3,T_B3,
    T_B3,T_B3,T_B3,T_B3,
};

// The Void Lord's fight form (music_development_score.c), the final act
// before this one: A-D, the development E-H, the exposed bridge, then the
// lifted and the tapping acts.
static const u8 hexa_form[MUSIC_FORM_SECTIONS] = {
    0,1,2,3, 0x08,0x09,0x0A,0x0B, 0x0C,0x0D,0x0E,0x0F, 0x1F,0x1E,0x1F,0x1B,
    0x98,0x99,0x9A,0x9B, 0x9C,0x9D,0x9E,0x9F, 0xE8,0xE9,0xEA,0xEE, 0xEE,0xEF,0xEF,0xEB,
};

static const music_variant_t hexa_music = {
    hexa_melody, hexa_bass,
    // 187.46 bpm sixteenths are 4.8 frames: 5 a row (179 bpm), 4 when the
    // frantic layer steps the tempo. The Void Lord's voicing, straight
    // (the take does not swing). Scale: B Aeolian, 95% of its note
    // time. The kit (#1459/#1503) is read off the take's drum stem: kick
    // on eighths 1, 5, 6 and 8 (the pickup into the next bar, its next
    // strongest kick), the snare's backbeat on 3 and 7; a fat snare, the
    // boom kick, toms and a roll in turn for fills, and an open hat.
    5, 0x40, 0xC2, 0x20, 5, 0xA5, 0, 0x0AD6, 0x7D, 0xB1, 0x44,
};

void music_play_hexa(void) BANKED {
    // #1529: the Suno take whole, in song mode (#1528), once it is
    // converted; this provisional 8-bar cut plays only without it.
    // The song carries its own drums, so no drive layer.
    if (music_song_select(MUSIC_HEXA)) return;
    music_load_wave(hexa_music.wave_shape);
    music_select_variant(&hexa_music, hexa_form,
        hexa_development_melody, hexa_development_bass,
        BANK(music_hexa_score), BANK(music_hexa_score), MUSIC_HEXA);
    // A boss theme: the frantic low-HP layer and the drive, as
    // music_play_boss opts the Colossi in.
    music_layers |= LAYER_FRANTIC_OK | LAYER_DRIVE;
}

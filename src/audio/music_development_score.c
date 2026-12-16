#pragma bank 3
#include <gb/gb.h>

#include "audio/music_score.h"

BANKREF(music_development_score)

// Every gameplay track has four additional development sections (E–H).
// Combined with the four opening sections in banks 6/7, these make each
// minute-long form a 128-row composition rather than a padded short loop.
const u8 stage_development_melody[MUSIC_STAGE_COUNT][64] = {
    { // Crystal Caverns — reflected facets, ascent, echo, homeward cadence
        T_D6,T_HOLD,T_C6,T_A5, T_F5,T_A5,T_E5,T_D5,
        T_C5,T_E5,T_G5,T_B5, T_A5,T_G5,T_E5,T_REST,
        T_F5,T_HOLD,T_C6,T_REST, T_C6,T_A5,T_HOLD,T_F5,
        T_E5,T_REST,T_B5,T_C6, T_B5,T_HOLD,T_E5,T_REST,
        T_D5,T_HOLD,T_F5,T_A5, T_REST,T_C6,T_A5,T_F5,
        T_G5,T_HOLD,T_B5,T_D6, T_C6,T_A5,T_G5,T_E5,
        T_C6,T_HOLD,T_A5,T_REST, T_F5,T_E5,T_HOLD,T_C5,
        T_D5,T_REST,T_A5,T_C6, T_A5,T_HOLD,T_D5,T_REST,
    },
    { // Verdant Hollow — new shoot, canopy dance, rain, rooted return
        T_C5,T_E5,T_G5,T_HOLD, T_G5,T_FS5,T_REST,T_D5,
        T_E5,T_HOLD,T_C6,T_B5, T_A5,T_G5,T_HOLD,T_REST,
        T_A5,T_C6,T_E6,T_HOLD, T_B5,T_G5,T_A5,T_FS5,
        T_E5,T_FS5,T_G5,T_B5, T_A5,T_FS5,T_E5,T_REST,
        T_G5,T_HOLD,T_E5,T_REST, T_C5,T_HOLD,T_D5,T_E5,
        T_FS5,T_A5,T_C6,T_REST, T_B5,T_G5,T_E5,T_REST,
        T_D5,T_E5,T_FS5,T_HOLD, T_A5,T_G5,T_REST,T_E5,
        T_C5,T_HOLD,T_G5,T_C6, T_B5,T_A5,T_HOLD,T_REST,
    },
    { // Ember Depths — bellows, running fire, ash hush, rekindling
        T_C6,T_HOLD,T_REST,T_A5, T_F5,T_HOLD,T_E5,T_REST,
        T_D5,T_F5,T_A5,T_HOLD, T_G5,T_E5,T_D5,T_REST,
        T_E5,T_A5,T_AS5,T_C6, T_A5,T_G5,T_F5,T_E5,
        T_D5,T_REST,T_C5,T_D5, T_E5,T_HOLD,T_REST,T_REST,
        T_A5,T_HOLD,T_E5,T_REST, T_F5,T_HOLD,T_C5,T_REST,
        T_D5,T_HOLD,T_REST,T_F5, T_E5,T_C5,T_HOLD,T_REST,
        T_C5,T_REST,T_E5,T_G5, T_A5,T_HOLD,T_AS5,T_REST,
        T_G5,T_F5,T_E5,T_C5, T_D5,T_HOLD,T_A5,T_REST,
    },
    { // Frost Vault — thawing bell, prismatic run, whiteout, stillness
        T_D6,T_HOLD,T_B5,T_G5, T_E6,T_HOLD,T_CS6,T_A5,
        T_B5,T_G5,T_FS5,T_E5, T_D5,T_FS5,T_A5,T_REST,
        T_G5,T_HOLD,T_B5,T_REST, T_E6,T_HOLD,T_CS6,T_REST,
        T_A5,T_HOLD,T_FS5,T_REST, T_FS5,T_A5,T_HOLD,T_REST,
        T_E5,T_HOLD,T_G5,T_REST, T_CS6,T_HOLD,T_A5,T_REST,
        T_FS5,T_HOLD,T_D5,T_REST, T_G5,T_B5,T_D6,T_HOLD,
        T_D6,T_HOLD,T_B5,T_REST, T_G5,T_HOLD,T_E5,T_REST,
        T_FS5,T_HOLD,T_CS6,T_REST, T_G5,T_D5,T_HOLD,T_REST,
    },
    { // Toxic Mire — bubble line, crooked waltz, sinking, surface light
        T_C5,T_HOLD,T_G5,T_GS5, T_C6,T_GS5,T_F5,T_DS5,
        T_D5,T_F5,T_GS5,T_D6, T_C6,T_GS5,T_G5,T_REST,
        T_F5,T_HOLD,T_C6,T_GS5, T_REST,T_DS5,T_F5,T_HOLD,
        T_C5,T_REST,T_G5,T_AS5, T_GS5,T_HOLD,T_DS5,T_REST,
        T_F5,T_HOLD,T_DS5,T_REST, T_D5,T_HOLD,T_C5,T_REST,
        T_GS5,T_HOLD,T_G5,T_F5, T_DS5,T_C5,T_HOLD,T_REST,
        T_C5,T_HOLD,T_F5,T_GS5, T_REST,T_D6,T_C6,T_HOLD,
        T_G5,T_REST,T_DS5,T_D5, T_C5,T_HOLD,T_C5,T_REST,
    },
    { // Shadow Keep — watch patrol, stairwell flight, apparition, resolve
        T_A5,T_HOLD,T_D5,T_F5, T_CS6,T_A5,T_G5,T_E5,
        T_D5,T_E5,T_G5,T_AS5, T_A5,T_G5,T_E5,T_REST,
        T_D5,T_HOLD,T_A5,T_REST, T_CS6,T_A5,T_F5,T_E5,
        T_HOLD,T_AS5,T_REST,T_D6, T_AS5,T_G5,T_F5,T_REST,
        T_D5,T_HOLD,T_A5,T_REST, T_CS6,T_HOLD,T_F5,T_REST,
        T_E5,T_G5,T_AS5,T_REST, T_A5,T_F5,T_D5,T_REST,
        T_CS5,T_HOLD,T_F5,T_REST, T_G5,T_E5,T_D5,T_CS5,
        T_HOLD,T_F5,T_REST,T_CS6, T_A5,T_E5,T_D5,T_REST,
    },
    { // Golden Temple — herald, procession, inner sanctum, benediction
        T_E5,T_G5,T_C6,T_E6, T_HOLD,T_C6,T_A5,T_G5,
        T_FS5,T_A5,T_D6,T_C6, T_B5,T_G5,T_E5,T_REST,
        T_C5,T_HOLD,T_C6,T_D6, T_E6,T_D6,T_C6,T_B5,
        T_A5,T_C6,T_E6,T_C6, T_G5,T_E5,T_G5,T_REST,
        T_C6,T_HOLD,T_G5,T_REST, T_E5,T_HOLD,T_D5,T_REST,
        T_FS5,T_REST,T_A5,T_C6, T_B5,T_G5,T_E5,T_REST,
        T_C5,T_HOLD,T_G5,T_B5, T_REST,T_D6,T_HOLD,T_C6,
        T_A5,T_FS5,T_HOLD,T_REST, T_E5,T_G5,T_HOLD,T_REST,
    },
    { // Bloodmoon — second rite, chase, eclipse hush, final invocation
        T_E6,T_HOLD,T_A5,T_E5, T_GS5,T_B5,T_D6,T_B5,
        T_A5,T_C6,T_E6,T_D6, T_C6,T_B5,T_A5,T_REST,
        T_A5,T_REST,T_E6,T_HOLD, T_C6,T_A5,T_REST,T_E5,
        T_D5,T_HOLD,T_B5,T_D6, T_REST,T_A5,T_GS5,T_REST,
        T_A5,T_HOLD,T_C6,T_REST, T_E6,T_HOLD,T_D6,T_REST,
        T_GS5,T_REST,T_E5,T_REST, T_D5,T_E5,T_GS5,T_REST,
        T_E5,T_REST,T_A5,T_HOLD, T_B5,T_A5,T_REST,T_E5,
        T_A5,T_HOLD,T_E6,T_C6, T_REST,T_GS5,T_A5,T_REST,
    },
    { // Void Sanctum — inversion, broken orbit, null field, uneasy return
        T_DS6,T_HOLD,T_B5,T_F5, T_C6,T_REST,T_GS5,T_D5,
        T_A5,T_DS5,T_REST,T_B5, T_F5,T_C6,T_REST,T_REST,
        T_D5,T_FS5,T_A5,T_C6, T_DS6,T_REST,T_D6,T_B5,
        T_GS5,T_HOLD,T_C5,T_DS5, T_B5,T_REST,T_F5,T_REST,
        T_C5,T_HOLD,T_REST,T_GS5, T_REST,T_REST,T_D6,T_HOLD,
        T_A5,T_REST,T_DS5,T_REST, T_B5,T_F5,T_REST,T_REST,
        T_C6,T_A5,T_F5,T_D5, T_DS5,T_GS5,T_B5,T_D6,
        T_C6,T_REST,T_GS5,T_DS5, T_C5,T_REST,T_REST,T_REST,
    },
};

const u8 stage_development_bass[MUSIC_STAGE_COUNT][16] = {
    { T_D3,T_C3,T_F3,T_E3, T_G3,T_D3,T_A3,T_C3, T_D3,T_F3,T_G3,T_A3, T_C3,T_G3,T_A3,T_D3 },
    { T_E3,T_D3,T_C3,T_B3, T_E3,T_FS3,T_G3,T_B3, T_C3,T_E3,T_FS3,T_D3, T_C3,T_D3,T_B3,T_E3 },
    { T_A3,T_AS3,T_F3,T_E3, T_A3,T_G3,T_AS3,T_A3, T_E3,T_F3,T_C3,T_E3, T_A3,T_AS3,T_E3,T_A3 },
    { T_G3,T_FS3,T_CS3,T_D3, T_G3,T_A3,T_CS3,T_G3, T_D3,T_A3,T_CS3,T_G3, T_A3,T_CS3,T_D3,T_G3 },
    { T_F3,T_DS3,T_C3,T_F3, T_F3,T_AS3,T_DS3,T_C3, T_F3,T_DS3,T_AS3,T_F3, T_C3,T_DS3,T_C3,T_F3 },
    { T_D3,T_CS3,T_AS3,T_D3, T_A3,T_G3,T_CS3,T_D3, T_D3,T_AS3,T_G3,T_A3, T_CS3,T_AS3,T_A3,T_D3 },
    { T_C3,T_G3,T_FS3,T_C3, T_C3,T_A3,T_D3,T_G3, T_E3,T_B3,T_FS3,T_G3, T_C3,T_A3,T_G3,T_C3 },
    { T_A3,T_GS3,T_F3,T_E3, T_A3,T_E3,T_F3,T_GS3, T_E3,T_F3,T_D3,T_A3, T_A3,T_GS3,T_E3,T_A3 },
    { T_C3,T_FS3,T_DS3,T_C3, T_C3,T_GS3,T_FS3,T_C3, T_D3,T_GS3,T_F3,T_C3, T_C3,T_DS3,T_FS3,T_C3 },
};

const u8 boss_development_melody[MUSIC_STAGE_COUNT][64] = {
    { // Crystal Colossus: bridge and development
        T_F5,T_HOLD,T_REST,T_F5, T_A5,T_HOLD,T_REST,T_C6,
        T_B5,T_A5,T_G5,T_A5, T_HOLD,T_HOLD,T_REST,T_REST,
        T_G5,T_HOLD,T_REST,T_G5, T_B5,T_HOLD,T_REST,T_D6,
        T_C6,T_B5,T_A5,T_B5, T_HOLD,T_HOLD,T_REST,T_REST,
        T_D5,T_REST,T_F5,T_REST, T_A5,T_REST,T_C6,T_REST,
        T_B5,T_REST,T_D6,T_REST, T_C6,T_REST,T_E6,T_HOLD,
        T_D6,T_C6,T_A5,T_C6, T_D6,T_E6,T_D6,T_C6,
        T_A5,T_G5,T_A5,T_C6, T_D6,T_HOLD,T_HOLD,T_REST,
    },
    { // Briar Crown: bridge and development
        T_B5,T_HOLD,T_REST,T_A5, T_G5,T_HOLD,T_REST,T_FS5,
        T_E5,T_HOLD,T_FS5,T_G5, T_A5,T_HOLD,T_REST,T_REST,
        T_C6,T_HOLD,T_REST,T_B5, T_A5,T_HOLD,T_REST,T_G5,
        T_FS5,T_HOLD,T_G5,T_A5, T_B5,T_HOLD,T_REST,T_REST,
        T_E5,T_B5,T_G5,T_B5, T_E6,T_B5,T_G5,T_B5,
        T_D6,T_A5,T_FS5,T_A5, T_D6,T_A5,T_FS5,T_HOLD,
        T_B5,T_REST,T_E6,T_REST, T_D6,T_REST,T_B5,T_REST,
        T_C6,T_HOLD,T_B5,T_A5, T_B5,T_HOLD,T_HOLD,T_REST,
    },
    { // Kilnback / Cinder Rex: bridge and development
        T_D6,T_HOLD,T_REST,T_C6, T_AS5,T_HOLD,T_REST,T_A5,
        T_G5,T_HOLD,T_A5,T_REST, T_F5,T_HOLD,T_E5,T_REST,
        T_E5,T_REST,T_F5,T_REST, T_G5,T_REST,T_A5,T_REST,
        T_AS5,T_REST,T_C6,T_REST, T_D6,T_HOLD,T_HOLD,T_REST,
        T_AS5,T_A5,T_F5,T_A5, T_AS5,T_A5,T_F5,T_A5,
        T_C6,T_AS5,T_G5,T_AS5, T_C6,T_AS5,T_G5,T_HOLD,
        T_D6,T_C6,T_AS5,T_A5, T_E6,T_HOLD,T_D6,T_REST,
        T_C6,T_AS5,T_A5,T_G5, T_A5,T_HOLD,T_HOLD,T_REST,
    },
    { // Frost Wyrm: bridge and development
        T_D5,T_REST,T_FS5,T_A5, T_HOLD,T_REST,T_FS5,T_REST,
        T_E5,T_REST,T_G5,T_B5, T_HOLD,T_REST,T_G5,T_REST,
        T_A5,T_REST,T_CS6,T_E6, T_HOLD,T_REST,T_CS6,T_REST,
        T_B5,T_REST,T_D6,T_FS5, T_HOLD,T_REST,T_A5,T_REST,
        T_G5,T_B5,T_D6,T_B5, T_A5,T_CS6,T_E6,T_CS6,
        T_B5,T_D6,T_FS5,T_D6, T_CS6,T_E6,T_G5,T_HOLD,
        T_E6,T_HOLD,T_D6,T_CS6, T_D6,T_HOLD,T_B5,T_REST,
        T_CS6,T_HOLD,T_A5,T_B5, T_G5,T_HOLD,T_HOLD,T_REST,
    },
    { // Mire Sovereign: bridge and development
        T_C6,T_HOLD,T_REST,T_C6, T_AS5,T_HOLD,T_GS5,T_REST,
        T_G5,T_HOLD,T_REST,T_G5, T_F5,T_HOLD,T_DS5,T_REST,
        T_DS6,T_HOLD,T_REST,T_DS6, T_D6,T_HOLD,T_C6,T_REST,
        T_AS5,T_HOLD,T_REST,T_AS5, T_GS5,T_HOLD,T_G5,T_REST,
        T_F5,T_GS5,T_C6,T_GS5, T_F5,T_GS5,T_C6,T_GS5,
        T_G5,T_AS5,T_D6,T_AS5, T_G5,T_AS5,T_D6,T_HOLD,
        T_C6,T_REST,T_DS6,T_REST, T_D6,T_REST,T_C6,T_REST,
        T_AS5,T_HOLD,T_GS5,T_G5, T_F5,T_HOLD,T_HOLD,T_REST,
    },
    { // Shadow Reaper: bridge and development
        T_F5,T_HOLD,T_E5,T_REST, T_F5,T_HOLD,T_E5,T_REST,
        T_D5,T_HOLD,T_CS5,T_REST, T_D5,T_HOLD,T_HOLD,T_REST,
        T_AS5,T_HOLD,T_A5,T_REST, T_AS5,T_HOLD,T_A5,T_REST,
        T_G5,T_HOLD,T_F5,T_REST, T_E5,T_HOLD,T_HOLD,T_REST,
        T_D5,T_F5,T_A5,T_D6, T_CS6,T_A5,T_F5,T_A5,
        T_AS5,T_G5,T_E5,T_G5, T_AS5,T_CS6,T_E6,T_HOLD,
        T_D6,T_REST,T_D6,T_REST, T_E6,T_REST,T_D6,T_CS6,
        T_AS5,T_HOLD,T_A5,T_G5, T_A5,T_HOLD,T_HOLD,T_REST,
    },
    { // Sun Golem: bridge and development
        T_E5,T_REST,T_E5,T_G5, T_C6,T_HOLD,T_REST,T_G5,
        T_A5,T_REST,T_A5,T_C6, T_E6,T_HOLD,T_HOLD,T_REST,
        T_D5,T_REST,T_D5,T_FS5, T_A5,T_HOLD,T_REST,T_FS5,
        T_G5,T_REST,T_G5,T_B5, T_D6,T_HOLD,T_HOLD,T_REST,
        T_C5,T_E5,T_G5,T_C6, T_B5,T_G5,T_E5,T_G5,
        T_D5,T_FS5,T_A5,T_D6, T_C6,T_A5,T_FS5,T_HOLD,
        T_E6,T_HOLD,T_D6,T_REST, T_E6,T_HOLD,T_D6,T_REST,
        T_C6,T_B5,T_C6,T_D6, T_C6,T_HOLD,T_HOLD,T_REST,
    },
    { // Blood Hydra: bridge and development
        T_E5,T_REST,T_E5,T_REST, T_A5,T_HOLD,T_GS5,T_REST,
        T_F5,T_REST,T_F5,T_REST, T_D6,T_HOLD,T_C6,T_REST,
        T_B5,T_REST,T_B5,T_REST, T_E6,T_HOLD,T_D6,T_REST,
        T_C6,T_REST,T_B5,T_REST, T_GS5,T_HOLD,T_A5,T_REST,
        T_A5,T_C6,T_E6,T_C6, T_A5,T_C6,T_E6,T_C6,
        T_GS5,T_B5,T_E6,T_B5, T_GS5,T_B5,T_E6,T_HOLD,
        T_F5,T_A5,T_D6,T_A5, T_F5,T_A5,T_D6,T_A5,
        T_E5,T_GS5,T_B5,T_E6, T_HOLD,T_REST,T_REST,T_REST,
    },
    { // Void Lord: bridge and development
        T_DS5,T_HOLD,T_REST,T_DS5, T_FS5,T_HOLD,T_REST,T_FS5,
        T_A5,T_HOLD,T_REST,T_A5, T_C6,T_HOLD,T_HOLD,T_REST,
        T_B5,T_HOLD,T_REST,T_A5, T_GS5,T_HOLD,T_REST,T_FS5,
        T_F5,T_HOLD,T_REST,T_DS5, T_D5,T_HOLD,T_HOLD,T_REST,
        T_C5,T_DS5,T_FS5,T_A5, T_C6,T_A5,T_FS5,T_DS5,
        T_D5,T_F5,T_GS5,T_B5, T_D6,T_B5,T_GS5,T_HOLD,
        T_C6,T_REST,T_DS6,T_REST, T_D6,T_REST,T_C6,T_REST,
        T_B5,T_A5,T_GS5,T_FS5, T_GS5,T_HOLD,T_HOLD,T_REST,
    },
};

const u8 boss_development_bass[MUSIC_STAGE_COUNT][16] = {
    { T_F3,T_F3,T_C3,T_C3, T_G3,T_G3,T_D3,T_D3, T_D3,T_F3,T_A3,T_C3, T_G3,T_A3,T_C3,T_D3 },
    { T_E3,T_E3,T_D3,T_D3, T_A3,T_A3,T_D3,T_D3, T_E3,T_E3,T_D3,T_A3, T_C3,T_C3,T_B3,T_E3 },
    { T_AS3,T_AS3,T_A3,T_A3, T_C3,T_D3,T_E3,T_G3, T_AS3,T_AS3,T_C3,T_C3, T_F3,T_G3,T_A3,T_A3 },
    { T_D3,T_D3,T_CS3,T_CS3, T_A3,T_A3,T_B3,T_B3, T_G3,T_A3,T_B3,T_CS3, T_A3,T_A3,T_D3,T_G3 },
    { T_C3,T_C3,T_DS3,T_DS3, T_GS3,T_GS3,T_AS3,T_AS3, T_F3,T_F3,T_G3,T_G3, T_GS3,T_AS3,T_C3,T_F3 },
    { T_D3,T_D3,T_A3,T_D3, T_AS3,T_AS3,T_A3,T_A3, T_D3,T_D3,T_G3,T_A3, T_AS3,T_AS3,T_A3,T_D3 },
    { T_E3,T_E3,T_A3,T_A3, T_D3,T_D3,T_B3,T_B3, T_C3,T_C3,T_D3,T_D3, T_A3,T_B3,T_C3,T_C3 },
    { T_A3,T_A3,T_D3,T_D3, T_E3,T_E3,T_A3,T_A3, T_A3,T_A3,T_E3,T_E3, T_D3,T_D3,T_E3,T_E3 },
    { T_DS3,T_DS3,T_FS3,T_A3, T_B3,T_GS3,T_F3,T_D3, T_C3,T_DS3,T_D3,T_F3, T_A3,T_GS3,T_FS3,T_C3 },
};

// Full forms use all eight ideas. Intro/base material (A–D), new bridge and
// development material (E–H), and a concise recapitulation are track-specific.
const u8 stage_forms[MUSIC_STAGE_COUNT][MUSIC_FORM_SECTIONS] = {
    { 0,0,1,0, 2,1,3,0, 1,2,3,1, 4,5,4,6, 5,6,7,4, 2,5,3,6, 0,2,1,3, 6,7,1,0 },
    { 0,1,0,1, 2,0,3,1, 0,2,1,3, 4,4,5,6, 5,7,6,4, 1,5,2,7, 0,2,1,3, 7,6,1,0 },
    { 0,1,2,0, 3,1,0,2, 4,0,5,3, 6,4,2,7, 5,6,1,4, 7,3,5,2, 0,4,1,6, 7,5,3,0 },
    { 0,1,0,2, 1,0,3,1, 0,2,1,3, 4,6,5,4, 6,7,5,6, 1,4,2,7, 0,2,3,1, 7,5,1,0 },
    { 0,0,1,2, 0,1,3,2, 1,0,2,3, 4,5,4,7, 6,5,7,4, 2,6,1,5, 0,2,3,1, 6,7,1,0 },
    { 0,1,1,0, 2,0,3,1, 1,2,0,3, 4,6,5,7, 4,5,7,6, 2,4,3,5, 0,1,2,3, 7,6,1,0 },
    { 0,0,1,3, 0,2,1,3, 1,0,2,3, 4,5,6,7, 5,4,7,6, 1,5,3,6, 0,2,1,3, 7,6,1,0 },
    { 0,1,0,3, 1,0,2,3, 0,2,1,3, 4,6,4,5, 7,6,5,7, 1,4,3,6, 0,1,3,2, 7,5,1,0 },
    { 0,0,2,0, 1,3,0,2, 2,0,3,1, 4,5,7,4, 6,7,5,6, 2,4,3,7, 1,0,2,3, 7,6,1,0 },
};

const u8 boss_forms[MUSIC_STAGE_COUNT][MUSIC_FORM_SECTIONS] = {
    // Crystal Colossus: A B C D Ad Bd Cd Dd Ed Fd Ed Gd Hxd Gxd Hxd Dxd A2xd B2xd C2xd D2xd E2xd F2xd G2xd H2xd A3td B3td C3td G3td H3td G3td H3td D3td
    { 0,1,2,3, 0x08,0x09,0x0A,0x0B, 0x0C,0x0D,0x0C,0x0E, 0x1F,0x1E,0x1F,0x1B, 0x98,0x99,0x9A,0x9B, 0x9C,0x9D,0x9E,0x9F, 0xE8,0xE9,0xEA,0xEE, 0xEF,0xEE,0xEF,0xEB },
    // Briar Crown: A B C D Ad Bd Cd Dd Ed Fd Gd Fd Hxd Gxd Hxd Dxd A2xd B2xd C2xd D2xd E2xd F2xd G2xd H2xd A3td B3td C3td G3td G3td H3td H3td D3td
    { 0,1,2,3, 0x08,0x09,0x0A,0x0B, 0x0C,0x0D,0x0E,0x0D, 0x1F,0x1E,0x1F,0x1B, 0x98,0x99,0x9A,0x9B, 0x9C,0x9D,0x9E,0x9F, 0xE8,0xE9,0xEA,0xEE, 0xEE,0xEF,0xEF,0xEB },
    // Kilnback / Cinder Rex: A B C D Ad Bd Cd Dd Fd Ed Fd Gd Hxd Gxd Hxd Dxd A2xd B2xd C2xd D2xd E2xd F2xd G2xd H2xd A3td B3td C3td G3td H3td H3td G3td D3td
    { 0,1,2,3, 0x08,0x09,0x0A,0x0B, 0x0D,0x0C,0x0D,0x0E, 0x1F,0x1E,0x1F,0x1B, 0x98,0x99,0x9A,0x9B, 0x9C,0x9D,0x9E,0x9F, 0xE8,0xE9,0xEA,0xEE, 0xEF,0xEF,0xEE,0xEB },
    // Frost Wyrm: A B C D Ad Bd Cd Dd Ed Gd Fd Gd Hxd Gxd Hxd Dxd A2xd B2xd C2xd D2xd E2xd F2xd G2xd H2xd A3td B3td C3td G3td G3td H3td G3td D3td
    { 0,1,2,3, 0x08,0x09,0x0A,0x0B, 0x0C,0x0E,0x0D,0x0E, 0x1F,0x1E,0x1F,0x1B, 0x98,0x99,0x9A,0x9B, 0x9C,0x9D,0x9E,0x9F, 0xE8,0xE9,0xEA,0xEE, 0xEE,0xEF,0xEE,0xEB },
    // Mire Sovereign: A B C D Ad Bd Cd Dd Ed Fd Ed Hd Hxd Gxd Hxd Dxd A2xd B2xd C2xd D2xd E2xd F2xd G2xd H2xd A3td B3td C3td G3td H3td G3td H3td D3td
    { 0,1,2,3, 0x08,0x09,0x0A,0x0B, 0x0C,0x0D,0x0C,0x0F, 0x1F,0x1E,0x1F,0x1B, 0x98,0x99,0x9A,0x9B, 0x9C,0x9D,0x9E,0x9F, 0xE8,0xE9,0xEA,0xEE, 0xEF,0xEE,0xEF,0xEB },
    // Shadow Reaper: A B C D Ad Bd Cd Dd Fd Gd Ed Gd Hxd Gxd Hxd Dxd A2xd B2xd C2xd D2xd E2xd F2xd G2xd H2xd A3td B3td C3td G3td G3td G3td H3td D3td
    { 0,1,2,3, 0x08,0x09,0x0A,0x0B, 0x0D,0x0E,0x0C,0x0E, 0x1F,0x1E,0x1F,0x1B, 0x98,0x99,0x9A,0x9B, 0x9C,0x9D,0x9E,0x9F, 0xE8,0xE9,0xEA,0xEE, 0xEE,0xEE,0xEF,0xEB },
    // Sun Golem: A B C D Ad Bd Cd Dd Gd Ed Fd Ed Hxd Gxd Hxd Dxd A2xd B2xd C2xd D2xd E2xd F2xd G2xd H2xd A3td B3td C3td G3td H3td G3td G3td D3td
    { 0,1,2,3, 0x08,0x09,0x0A,0x0B, 0x0E,0x0C,0x0D,0x0C, 0x1F,0x1E,0x1F,0x1B, 0x98,0x99,0x9A,0x9B, 0x9C,0x9D,0x9E,0x9F, 0xE8,0xE9,0xEA,0xEE, 0xEF,0xEE,0xEE,0xEB },
    // Blood Hydra: A B C D Ad Bd Cd Dd Ed Fd Ed Fd Hxd Gxd Hxd Dxd A2td B2td C2td D2td E2td F2td C2td D2td A3td B3td C3td F3td A3td C3td E3td D3td
    { 0,1,2,3, 0x08,0x09,0x0A,0x0B, 0x0C,0x0D,0x0C,0x0D, 0x1F,0x1E,0x1F,0x1B, 0xA8,0xA9,0xAA,0xAB, 0xAC,0xAD,0xAA,0xAB, 0xE8,0xE9,0xEA,0xED, 0xE8,0xEA,0xEC,0xEB },
    // Void Lord: A B C D Ad Bd Cd Dd Ed Fd Gd Hd Hxd Gxd Hxd Dxd A2xd B2xd C2xd D2xd E2xd F2xd G2xd H2xd A3td B3td C3td G3td G3td H3td H3td D3td
    { 0,1,2,3, 0x08,0x09,0x0A,0x0B, 0x0C,0x0D,0x0E,0x0F, 0x1F,0x1E,0x1F,0x1B, 0x98,0x99,0x9A,0x9B, 0x9C,0x9D,0x9E,0x9F, 0xE8,0xE9,0xEA,0xEE, 0xEE,0xEF,0xEF,0xEB },
};

// Compact non-gameplay cues live here too, preserving always-mapped ROM for
// the sequencer while keeping title/ending behavior unchanged.
const u8 title_melody[32] = {
    T_A5,T_REST,T_C6,T_REST, T_E6,T_REST,T_C6,T_REST,
    T_B5,T_REST,T_G5,T_REST, T_A5,T_REST,T_REST,T_REST,
    T_A5,T_REST,T_D6,T_REST, T_C6,T_REST,T_A5,T_REST,
    T_G5,T_REST,T_E5,T_REST, T_A5,T_REST,T_REST,T_REST,
};
const u8 title_bass[8] = { T_A3,T_A3,T_G3,T_G3,T_C3,T_C3,T_D3,T_A3 };
const u8 victory_melody[32] = {
    T_C5,T_E5,T_G5,T_C6, T_G5,T_C6,T_E6,T_C6,
    T_D5,T_G5,T_B5,T_D6, T_B5,T_D6,T_D6,T_REST,
    T_C5,T_E5,T_G5,T_C6, T_E6,T_C6,T_G5,T_E5,
    T_C6,T_C6,T_C6,T_REST, T_C6,T_REST,T_REST,T_REST,
};
const u8 gameover_melody[32] = {
    T_A5,T_REST,T_G5,T_REST, T_F5,T_REST,T_E5,T_REST,
    T_D5,T_REST,T_C5,T_REST, T_D5,T_REST,T_REST,T_REST,
    T_A5,T_REST,T_G5,T_REST, T_E5,T_REST,T_D5,T_REST,
    T_C5,T_REST,T_C5,T_REST, T_REST,T_REST,T_REST,T_REST,
};

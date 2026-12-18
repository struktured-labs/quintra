// Four-channel adaptive sequencer: CH2 authored melody, CH3 authored bass,
// plus generated CH1 harmony and CH4 percussion whenever SFX are not using
// those channels. Gameplay tracks are 32-section dramatic forms.
#ifndef QUINTRA_AUDIO_MUSIC_H
#define QUINTRA_AUDIO_MUSIC_H

#include <gb/gb.h>
#include "core/types.h"

#define MUSIC_STAGE_COUNT 9
#define MUSIC_BOSS_BASE   9
#define MUSIC_TITLE       18
#define MUSIC_VICTORY     19
#define MUSIC_GAMEOVER    20
#define MUSIC_VILLAGE     21
#define MUSIC_RIFTWILD    22
#define MUSIC_HOLLOW_RIFTWILD 23
#define MUSIC_RIFTWILD_DEN 24     // hidden mini-dungeons (#279)
#define MUSIC_HEXA        25      // Hexa Dragmar's sanctum, the final boss (#1529)
#define MUSIC_STOPPED     0xFF
// #1283: at or below this many half-hearts (2 hearts) a boss theme turns
// frantic; above it, back to the heroic arrangement.
#define MUSIC_FRANTIC_HP  4
// A boss theme: the nine Colossi (9..17) and Hexa Dragmar. The sequencer
// drums from the first bar and arranges the sections as a fight for these.
#define MUSIC_IS_BOSS(id) ((u8)((id) - MUSIC_BOSS_BASE) < MUSIC_STAGE_COUNT \
    || (id) == MUSIC_HEXA)

enum {
    MUSIC_CONTEXT_EXPLORE = 0,
    MUSIC_CONTEXT_MERCHANT,
    MUSIC_CONTEXT_SANCTUARY,
    MUSIC_CONTEXT_MINIBOSS,
};

extern u8 music_track_id;       // observable stable music number
extern u8 music_stage_number;   // requested stage, normalized by player
extern u8 music_frame_div;    // frames into the current row (#435 holds it)
extern u8 music_row;            // current sequencer row (read-only telemetry)
extern u8 music_form_step;      // current 16-row section, 0..31
extern u8 music_pattern_row;    // row within the current section, 0..15
extern u8 music_motif;          // authored idea A..H as 0..7
// Phrase-latched adaptive orchestration. The director writes pending values
// from room state; the sequencer adopts them only on a 16-row boundary.
extern u8 music_health_tier;     // 0 healthy .. 3 critical
extern u8 music_threat_tier;     // 0 clear .. 3 crowded/close
extern u8 music_context;         // MUSIC_CONTEXT_*
extern u8 music_power_tier;      // 1 when the run build outpaces its stage
extern u8 music_relic_tier;      // 0 absent, 1 near, 2 within discovery range
extern u8 music_health_target;
extern u8 music_threat_target;
extern u8 music_context_target;
extern u8 music_power_target;
extern u8 music_relic_target;
// The track's drums (#1456, music_data.c): the kit byte, then the kick and
// snare grooves, one bit an eighth of the bar.
extern u8 music_drum_timbre;
extern u8 music_drum_strong;
extern u8 music_drum_soft;
extern u8 music_layers;          // MUSIC_LAYER_FRANTIC: the low-HP layer plays (#1283)
#define MUSIC_LAYER_FRANTIC 0x80

void music_play_stage(void);    // unique ids 0..8
void music_play_boss(void);     // matching boss ids 9..17
void music_play_village(void) BANKED;
void music_play_riftwild(void) BANKED;
void music_play_hollow_riftwild(void) BANKED;
void music_play_riftwild_den(void) BANKED;
void music_play_hexa(void) BANKED;
void music_play_title(void);
void music_play_victory(void);
void music_play_gameover(void);
void music_stop(void);
void music_tick(void);          // call once per frame

#endif

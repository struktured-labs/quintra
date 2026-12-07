// Walk-in ditty (#435): a short original "your adventure begins" fanfare
// for the stage-entry vignette and for Continue. While it plays the music
// sequencer is frozen (music_tick returns early, music_load_wave defers), so
// a stage track selected under it starts cleanly once the ditty ends.
#ifndef QUINTRA_AUDIO_JINGLE_H
#define QUINTRA_AUDIO_JINGLE_H

#include <gb/gb.h>
#include "core/types.h"

#define JINGLE_IDLE    0
#define JINGLE_PLAYING 1
// Hold the music and wait for the room reveal, then play.
#define JINGLE_WAITING 2

extern u8 jingle_state;
extern u8 jingle_step;      // telemetry: score step reached (0..JINGLE_END)
extern u8 jingle_plays;     // telemetry: ditties started since power-on

// Start the ditty now (the walk is on screen).
void jingle_play(void) BANKED;
// Continue, or a skipped vignette: freeze music (silencing the ditty if it
// is playing) and start the ditty from the top when the room reveals.
void jingle_queue(void) BANKED;
// Per hardware frame from audio_tick, only while jingle_state != IDLE.
void jingle_tick(void) BANKED;

#endif

// Walk-in ditty (#435): a short original "your adventure begins" fanfare
// for the stage-entry vignette and for Continue. While it waits or plays it
// holds the music sequencer on its row (music_frame_div), so a stage track
// selected under it starts cleanly once the ditty ends.
#ifndef QUINTRA_AUDIO_JINGLE_H
#define QUINTRA_AUDIO_JINGLE_H

#include <gb/gb.h>
#include "core/types.h"

#define JINGLE_IDLE    0
#define JINGLE_PLAYING 1
// Hold the music and wait for the room reveal, then play.
#define JINGLE_WAITING 2
// Started, but step 0 waits for the next real VBlank (see start()).
#define JINGLE_HOLD    3

extern u8 jingle_state;
extern u8 jingle_t;         // frames played (6 per step, 144 at the end)

// Start the ditty now (the walk is on screen).
void jingle_play(void) BANKED;
// Continue, or a skipped vignette: freeze music (silencing the ditty if it
// is playing) and start the ditty from the top when the room reveals.
void jingle_queue(void) BANKED;
// Per hardware frame from audio_tick, only while jingle_state != IDLE.
void jingle_tick(void) BANKED;

#endif

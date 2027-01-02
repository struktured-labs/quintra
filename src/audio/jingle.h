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
// A dungeon picture is up and its ditty comes at frame 8: the stage track
// waits at its top, silent, until the ditty has played (#2095).
#define JINGLE_PENDING 4

extern u8 jingle_state;
extern u8 jingle_t;         // frames played (6 per step, 144 at the end)

// Start the ditty now (the walk is on screen).
void jingle_play(void) BANKED;
// Continue: freeze music and start the ditty when the room reveals.
void jingle_queue(void) BANKED;
// A skipped walk-in picture (#1769). The room load turns the LCD off, which
// stops VBlank and would stall the ditty mid-note, so it falls silent and goes
// on from the same frame when the room reveals: every note once. Nothing to do
// when it is over or never began.
void jingle_carry(void) BANKED;
// A dungeon picture that will play the ditty (#2095). The stage track
// room entry already selected would otherwise play under the picture's art
// load, then resume mid-phrase after the ditty: restart it at its top and
// hold it there, silent, until the ditty ends. Not a stage track: no-op.
void jingle_arm(void) BANKED;
// Per hardware frame from audio_tick, only while jingle_state != IDLE.
void jingle_tick(void) BANKED;

#endif

// Register-level music sequencer and sound-effect dispatcher.
#ifndef QUINTRA_AUDIO_H
#define QUINTRA_AUDIO_H

#include <gb/gb.h>
#include "core/types.h"

// Boot-only, so it lives in a switchable bank (audio_boot.c): the home
// bank is nearly full.
void audio_init(void) BANKED;
void audio_tick(void);

#endif

#ifndef QUINTRA_AUDIO_SPLASH_STING_H
#define QUINTRA_AUDIO_SPLASH_STING_H
// The studio splash's bass drop (#1762). Bank 63.
#include <gb/gb.h>
#include "core/types.h"

#define STING_END 90u     // the last splash frame it writes

// Once per splash frame with splash_t (1..). 0 silences it: call it on every
// way out of the splash.
void splash_sting(u8 t) BANKED;

#endif

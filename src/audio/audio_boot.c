#pragma bank 33
// Boot-time APU setup, out of the nearly full home bank (#435).

#include <gb/gb.h>

#include "audio/audio.h"
#include "game/loop.h"

extern u8 audio_vbl_epoch;

void audio_init(void) BANKED {
    NR52_REG = 0x80;   // sound on
    NR50_REG = 0x77;   // max master volume both channels
    NR51_REG = 0xFF;   // all channels to both outputs
    audio_vbl_epoch = g_vbl_epoch;
}

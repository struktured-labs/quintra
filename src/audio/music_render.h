#ifndef QUINTRA_MUSIC_RENDER_H
#define QUINTRA_MUSIC_RENDER_H

#include <gb/gb.h>

#include "core/types.h"

// The music-only render ROM's loop (#1431, banked since #1670). Never returns.
void music_render_main(void) BANKED;

#endif

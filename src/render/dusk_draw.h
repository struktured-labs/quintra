#ifndef QUINTRA_DUSK_DRAW_H
#define QUINTRA_DUSK_DRAW_H
#include "core/types.h"
/* Duskharrow's body from shadow_OAM cell `oam`; returns the first free cell. */
u8 dusk_oam_draw(u8 oam, u8 sx, u8 sy, u8 pal, u8 hide) BANKED;
#endif

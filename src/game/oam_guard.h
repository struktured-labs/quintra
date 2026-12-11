#ifndef QUINTRA_OAM_GUARD_H
#define QUINTRA_OAM_GUARD_H
#include <gb/gb.h>
#include "core/types.h"

/* Bracket room_draw's shadow-OAM build. While it runs, a VBlank shows the
   last finished build instead of a half-written one (#512). See oam_guard.c. */
void oam_guard_begin(void) BANKED;
void oam_guard_end(void) BANKED;

#endif

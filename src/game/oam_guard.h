#ifndef QUINTRA_OAM_GUARD_H
#define QUINTRA_OAM_GUARD_H
#include <gb/gb.h>
#include "core/types.h"

/* Bracket a frame's shadow-OAM build: VBlank DMA is held off in between
   (at most one skipped DMA in a row). See oam_guard.c. */
void oam_guard_begin(void) BANKED;
void oam_guard_end(void) BANKED;

#endif

#ifndef QUINTRA_OAM_GUARD_H
#define QUINTRA_OAM_GUARD_H
#include <gb/gb.h>
#include "core/types.h"

/* Bracket room_draw's shadow-OAM build. While it runs, a VBlank shows the
   last finished build instead of a half-written one (#512). See oam_guard.c. */
/* Non-zero only between oam_guard_begin() and oam_guard_end(): room_draw's
   guarded build (oam_guard.c's OG_STATE, HRAM 0xFF9E). */
#define OAM_GUARD_BUILDING (*(volatile u8 *)0xFF9E)
void oam_guard_begin(void) BANKED;
void oam_guard_end(void) BANKED;

#endif

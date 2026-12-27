#ifndef QUINTRA_GAME_OAM_CAP_H
#define QUINTRA_GAME_OAM_CAP_H
/* At most 10 OBJs on a scanline: through the large-boss body (#1028), and
   on every other line by hiding, round robin, the generic pass's enemies
   and shots, then FX and pickups first of all (#1038, #1145), and whole
   Cinder pack Kilnbacks between the two (#1202); beside a large boss row,
   the boss bar's excess cells, in turn (#1229, #1241). See oam_cap.c. */
#include <gb/gb.h>
#include "core/types.h"

#define OAM_CAP_PER_LINE 10
#define OAM_CAP_PROTECTED 4   /* OAM 0..3: the hero, never hidden */
/* OAM attr bit 4 (the DMG palette select, ignored on CGB): the draw scan
   sets it on FX and pickups, the OBJs the line pass hides first (#1038).
   It is never cleared (CGB ignores it): the pass reads it only in the
   generic pass's cells, which that pass rewrites every build. */
#define OAM_CAP_LOW 0x10

void oam_cap_restore(void) BANKED;  /* after oam_guard_begin(), before drawing */
void oam_cap_apply(void) BANKED;    /* after the build, before oam_guard_end() */
/* oam_guard_begin() + oam_cap_restore(), and oam_cap_apply() +
   oam_guard_end(): a guarded, capped build's bracket. */
void oam_cap_begin(void) BANKED;
void oam_cap_end(void) BANKED;
/* 1 if the lines lines_pairs calls full all hold 10 or fewer (#1883). */
u8 oam_cap_fits(void) BANKED;
/* After an apply that hid something: gives back every OBJ whose own eight
   lines still have room (oam_cap_exact.c, #1883). */
void oam_cap_exact(void) BANKED;

extern u8 oam_cap_hidden;
extern u8 oam_cap_late;     /* 1: the last build over 10 had no time for these two */
extern u8 oam_cap_lines_off;           /* tests: 1 skips the line pass */
extern u8 oam_cap_hid_y[40];
/* The generic entity pass (#1145): its first cell, and the cells of the one
   Colossus body it drew (boss_hi == 0: none). */
extern u8 oam_cap_gen_lo, oam_cap_boss_lo, oam_cap_boss_hi;           /* OBJs hidden by the last apply (tests) */
#endif

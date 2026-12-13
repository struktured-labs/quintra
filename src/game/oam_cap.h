#ifndef QUINTRA_GAME_OAM_CAP_H
#define QUINTRA_GAME_OAM_CAP_H
/* At most 10 OBJs on a scanline: through the large-boss body (#1028), and
   anywhere else by hiding FX and pickups (#1038). See oam_cap.c. */
#include <gb/gb.h>
#include "core/types.h"

#define OAM_CAP_PER_LINE 10
#define OAM_CAP_PROTECTED 4   /* OAM 0..3: the hero, never hidden */
/* OAM attr bit 4 (the DMG palette select, ignored on CGB): the draw scan
   sets it on FX and pickups, the OBJs the line pass may hide (#1038).
   The line pass clears it on the OBJs it scans; a build that skips the
   pass for time leaves it set, which CGB ignores. */
#define OAM_CAP_LOW 0x10

void oam_cap_restore(void) BANKED;  /* after oam_guard_begin(), before drawing */
void oam_cap_apply(void) BANKED;    /* after the build, before oam_guard_end() */

extern u8 oam_cap_hidden;
extern u8 oam_cap_lines_off;           /* tests: 1 skips the line pass */
extern u8 oam_cap_tagged;              /* draw scan: set when it tags an OBJ */
extern u8 oam_cap_late;                /* tests: count of builds that skipped the pass */
extern u8 oam_cap_hid_y[40];           /* OBJs hidden by the last apply (tests) */
#endif

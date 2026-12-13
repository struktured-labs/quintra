#ifndef QUINTRA_GAME_OAM_CAP_H
#define QUINTRA_GAME_OAM_CAP_H
/* At most 10 OBJs on a scanline through the large-boss body (#1028). See oam_cap.c. */
#include <gb/gb.h>
#include "core/types.h"

#define OAM_CAP_PER_LINE 10
#define OAM_CAP_PROTECTED 4   /* OAM 0..3: the hero, never hidden */

void oam_cap_restore(void) BANKED;  /* after oam_guard_begin(), before drawing */
void oam_cap_apply(void) BANKED;    /* after the build, before oam_guard_end() */

extern u8 oam_cap_hidden;
extern u8 oam_cap_hid_y[40];           /* OBJs hidden by the last apply (tests) */
#endif

#ifndef QUINTRA_GAME_KILN_CURTAIN_H
#define QUINTRA_GAME_KILN_CURTAIN_H
// The Kiln King's curtains (#1766), on the shared bullet kit; kiln.c calls.
// Spec: docs/superpowers/specs/2026-12-25-bullet-kit.md
#include <gb/gb.h>
#include "core/types.h"

// Chimney c lights: a ring of stars unrolls (Act II) or a double helix of
// diamonds winds (Act III) out of it.
void kiln_smoke_volley(u8 c) BANKED;
// A burst, all at once from (x, y).
#define SPIT_SEAM 0               // Act III's white heat: a petal burst
#define SPIT_ORB  1               // Act IV: a slow orb that bursts
#define SPIT_FAN  6               // a fan of six, the hero on a gap
#define SPIT_FAN2 7               // the next: seven, through the six's gaps
void kiln_spit(u8 x, u8 y, u8 what) BANKED;
// Every kiln tick: the stream from the smoking chimney. Choking it cuts the
// stream, and so does the Eruption's omen.
void kiln_curtain_tick(void) BANKED;

#endif

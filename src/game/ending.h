// Animated ending (#326, spec 2026-11-10-animated-ending.md): the 16 s Void
// Lord ending and the 8 s Hexa Dragmar coda, played on SCREEN_VICTORY before
// the results page. victory.c owns the screen; this file owns the scene.
#ifndef QUINTRA_GAME_ENDING_H
#define QUINTRA_GAME_ENDING_H

#include <gb/gb.h>
#include "core/types.h"
#include "game/spawn_reach.h"

#define ENDING_VOID_LORD 0
#define ENDING_HEXA_CODA 1

#define ENDING_VOID_FRAMES 960u
#define ENDING_HEXA_FRAMES 480u
// START is ignored this long, so the press that landed the killing blow (or
// a pause) cannot skip an ending nobody saw.
#define ENDING_SKIP_GUARD 20u

// ending_start flags: the Hexa Dragmar gate as it stands on this clear.
#define ENDING_DRAGMAR_READY 0x01   // results will offer A=DRAGMAR
#define ENDING_HAS_ECHO      0x02   // Road Echo found this run
#define ENDING_HAS_REAPER    0x04   // a Stage Reaper slain this run (#327)

// Frame counter of the running ending (0 when none). Tests read it.
// The frame counter lives in borrowed scratch (spawn_reach.h, bytes 266..267).
#define ending_frame (*(u16 *)SCRATCH_ENDING)

// Call behind the palette veil, console font loaded: draws the scene, loads
// its tiles and palettes. The caller lifts the veil and shows the champions.
void ending_start(u8 kind, u8 flags) BANKED;
// One frame. Returns 1 when the ending has finished or START skipped it.
u8 ending_step(u8 pressed) BANKED;
// Parks every object and hides sprites. The caller redraws the screen.
void ending_stop(void) BANKED;

#endif

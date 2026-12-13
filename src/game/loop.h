#ifndef QUINTRA_GAME_LOOP_H
#define QUINTRA_GAME_LOOP_H

#include "core/types.h"
#include "game/screen.h"

extern screen_id_t loop_current_screen;
extern u16         loop_frame_counter;

// Real 60Hz vblank count from a VBL ISR. Dense combat may run below video
// rate, so loop counts are not wall time; this remains the run-clock source.
// Consumers drain it (e.g. run clock: subtract 60 per counted second).
extern volatile u8 g_vbl_ticks;
// Free-running VBlank epoch for subsystems that need wall-clock deltas without
// consuming the run-clock accumulator above. Unsigned 8-bit subtraction is
// wrap-safe because the main loop observes it far more often than every 256 VBlanks.
extern volatile u8 g_vbl_epoch;
// g_vbl_epoch as this loop pass began (#555): one fixed point in every pass,
// so a clock read late in a slow pass does not jitter against the video frame.
extern u8 loop_pass_vbl;
extern u8 loop_pass_ly;

void loop_init(screen_id_t start);
void loop_run(void);
void loop_switch(screen_id_t next);   // exit current screen, enter next

#endif

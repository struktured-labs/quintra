#ifndef QUINTRA_GAME_CONTINUE_CURTAIN_H
#define QUINTRA_GAME_CONTINUE_CURTAIN_H

#include "core/types.h"

// CONTINUE only (#511): run room generation with the LCD on behind a black
// screen. up() returns 0 when it did nothing; pass its result to down().
u8 room_continue_curtain_up(void) BANKED;
void room_continue_curtain_down(u8 saved) BANKED;

#endif

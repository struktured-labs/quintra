#ifndef QUINTRA_GAME_VICTORY_H
#define QUINTRA_GAME_VICTORY_H


#include <gb/gb.h>
#include "core/types.h"
#include "game/screen.h"

// victory_ending_beat: 0 the Void Lord ending, 4 the Hexa coda, 3 the
// results page, 5 the credits roll between an ending and the results (#1277).
extern u8 victory_ending_beat;
#define VICTORY_BEAT_CREDITS 5u

void        victory_enter(void);
void        victory_exit(void);
screen_id_t victory_tick(u8 keys, u8 pressed);
void        victory_draw(void);

#endif

// Boss Rush: SELECT swaps the B tool in the fight (#1758).
#ifndef QUINTRA_GAME_RUSH_SWAP_H
#define QUINTRA_GAME_RUSH_SWAP_H

#include <gb/gb.h>
#include "core/types.h"

void rush_swap(void) BANKED;         // SELECT pressed
void rush_swap_tick(void) BANKED;    // each room tick while rush_swap_ticks
extern u8 rush_swap_ticks;

#endif

#ifndef QUINTRA_BRIAR_MINIS_H
#define QUINTRA_BRIAR_MINIS_H
// Little Briar snakes (#2061): briar_fx.c's snakelets with a tail of thorn
// beads that coil, stretch and close up like her neck. See briar_minis.c.
#include <gb/gb.h>
#include "core/types.h"

#define MINI_SEGS      2        // beads behind each head: three OBJ a snake
#define MINI_GAP_COIL  2        // px apart, wound up
#define MINI_GAP_REST  4        // ...slithering
#define MINI_GAP_MAX   7        // ...pulled out by the dash
#define MINI_HOLD      6        // ticks a bead lasts once nobody moves it
#define SPR_BRIAR_BEAD 142      // 142..143, OBJ bank 1, after her food

extern u8 mini_head[];          // per snakelet: its head's slot, 0xFF none
extern u8 mini_gap[];

void briar_minis_load(void) BANKED;
// A snakelet just hatched in slot idx: it takes a free snake.
void briar_minis_adopt(u8 idx) BANKED;
// Every other crown tick, from briar_fx_tick.
void briar_minis_tick(void) BANKED;
#endif

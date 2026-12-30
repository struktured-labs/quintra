#ifndef QUINTRA_GAME_PRISM_GATE_CATCH_H
#define QUINTRA_GAME_PRISM_GATE_CATCH_H

#include <gb/gb.h>
#include "core/types.h"

// #1838: note every enemy overlapping the 16px gate whose top-left pixel is
// (x, y) as it rises; then, after all coupled gates are painted, settle them.
void prism_gate_catch(u8 x, u8 y) BANKED;
void prism_gate_settle(void) BANKED;

#endif

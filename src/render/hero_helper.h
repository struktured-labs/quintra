#ifndef QUINTRA_RENDER_HERO_HELPER_H
#define QUINTRA_RENDER_HERO_HELPER_H
#include <gb/gb.h>
#include "core/types.h"
// Whose picture this run's dug-up helper wears (0..4): never the hero in play,
// and the same one all run.
u8 hero_helper_who(void) BANKED;
u8 hero_helper_palette(void) BANKED;         // their OBJ palette in a room
void hero_helper_step(u8 beat) BANKED;       // 0 standing, 1 and 2 the two steps
void hero_helper_ghost(u8 who, u8 tile) BANKED;   // any hero, OBJ bank 1
#endif

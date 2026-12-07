#ifndef QUINTRA_GAME_LORE_TEXT_H
#define QUINTRA_GAME_LORE_TEXT_H

// Lane 14 lore text in bank 34 (lore_text.c). class_select_draw_lore is
// declared in class_select.h.
#include <gb/gb.h>
#include "core/types.h"

// Lore A3: the Colossus title card. part 0 writes the boss name at the
// dialog's cursor; part 1 draws the card body (rows 5-11).
void boss_card_draw(u8 stage, u8 part) BANKED;
// At a Colossus door: its call, and the card in dungeons (returns 1 when
// the room should open SCREEN_DIALOG). Not in Boss Rush or the Riftwild.
u8 boss_door(u8 stage) BANKED;

#endif

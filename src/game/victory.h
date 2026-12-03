#ifndef QUINTRA_GAME_VICTORY_H
#define QUINTRA_GAME_VICTORY_H


#include <gb/gb.h>
#include "core/types.h"
#include "game/screen.h"

void        victory_enter(void);
void        victory_exit(void);
screen_id_t victory_tick(u8 keys, u8 pressed);
void        victory_draw(void);

// Hexa Dragmar offer (victory_dragmar.c, #327).
u8   victory_dragmar_ready(void) BANKED;
void victory_dragmar_hint(void) BANKED;

#endif

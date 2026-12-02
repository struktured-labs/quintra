#ifndef QUINTRA_GAME_INVENTORY_H
#define QUINTRA_GAME_INVENTORY_H


#include <gb/gb.h>
#include "core/types.h"
#include "game/screen.h"

void        inventory_enter(void);
void        inventory_exit(void);
screen_id_t inventory_tick(u8 keys, u8 pressed);
void        inventory_draw(void);
// Writes an item's name, padded to 11 characters, at the text cursor.
void        inventory_write_item_name(u8 id) BANKED;

#endif

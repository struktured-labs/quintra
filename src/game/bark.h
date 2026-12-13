#ifndef QUINTRA_GAME_BARK_H
#define QUINTRA_GAME_BARK_H

// Lore A6: wayfarer/resident proximity barks in a strip under the HUD.
#include <gb/gb.h>
#include "core/types.h"
#include "game/entity.h"

extern u8 bark_state;   // 0 armed, 1 spent, 0x80|stamp while showing

void bark_update(entity_t *e) BANKED;
void bark_reset(void) BANKED;
void bark_area_card(u8 hollow) BANKED;   // #1011 Riftwild card, window
// A door step hides a strip still showing and re-arms the next room (#932).
void bark_room_change(void) BANKED;

#endif

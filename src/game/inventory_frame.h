#ifndef QUINTRA_GAME_INVENTORY_FRAME_H
#define QUINTRA_GAME_INVENTORY_FRAME_H

#include "core/types.h"

void inventory_draw_pack_frames(void) BANKED;
void inventory_draw_slot_frames(void) BANKED;
void inventory_attr_row(u8 y, u8 slot) BANKED;

#endif

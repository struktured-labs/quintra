#ifndef QUINTRA_GAME_INVENTORY_SLOTS_H
#define QUINTRA_GAME_INVENTORY_SLOTS_H

#include "core/types.h"

// PACK SLOTS page (#301): the 16 Pack slots as a selectable icon grid, what
// each one holds, and what is equipped. Sits on the SELECT cycle between
// B ITEMS and GEAR.
#define INVENTORY_SLOTS_STAY 0
#define INVENTORY_SLOTS_EXIT 1   // resume the room (B/START, or a tool used)
#define INVENTORY_SLOTS_NEXT 2   // SELECT: on to GEAR

// The cursor (0..15) lives in SCRATCH_PACK_SLOTS[0] (spawn_reach.h).

void inventory_slots_enter(void) BANKED;
u8 inventory_slots_tick(u8 pressed) BANKED;
// The Pack glyph (pickup art) for an item id; relics without an items[]
// entry use it when dropped on the floor (#972).
u8 pack_item_icon(u8 id) BANKED;

#endif

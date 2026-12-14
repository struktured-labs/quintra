#ifndef QUINTRA_GAME_DUNGEON_LAW_H
#define QUINTRA_GAME_DUNGEON_LAW_H

#include <gb/gb.h>
#include "core/types.h"

// Project the dungeon's persistent WAX/WANE rule into the current room.
// `live` animates each changed tile; room generation uses the silent path.
void dungeon_law_apply_room(u8 live) BANKED;
void dungeon_law_draw_pack(void) BANKED;

// Contextual switch activation. The player path computes its feet tile;
// elemental/Oath projectiles can target the explicit coordinates directly.
u8 dungeon_law_try_player_toggle(void) BANKED;
u8 dungeon_law_player_at_switch(void) BANKED;
u8 dungeon_law_try_toggle_at(u8 tx, u8 ty) BANKED;

// #1092: the current room's switch/altar tile (0xFF = none) and its pulse,
// called by the room loop every 16 frames while law_switch_x != 0xFF.
extern u8 law_switch_x, law_switch_y;
void dungeon_law_switch_pulse(void) BANKED;

#endif

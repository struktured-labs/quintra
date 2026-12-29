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

// #2007: the current room's switch or altar is one 2x2 face (16x16 px) whose
// top-left tile is (law_switch_x, law_switch_y), 0xFF when the room has none.
// All four cells are BGT_SWITCH, and the face is pressed anywhere on them. It
// is drawn from one quarter in VRAM bank 1 (BG 33, the Riftwild atlas's slot,
// never used in a dungeon room), flipped across the face. The loop calls the
// glint every 16 frames while law_switch_x != 0xFF: a short shine on the art
// now and then, never a colour change.
extern u8 law_switch_x, law_switch_y;
void dungeon_law_switch_pulse(void) BANKED;
#define LAW_FACE_TILE BGT_SWITCH
#define LAW_FACE_AT(x, y) (law_switch_x != 0xFF \
    && (u8)((u8)(x) - law_switch_x) < 2u && (u8)((u8)(y) - law_switch_y) < 2u)
// A face cell's attribute: its palette, VRAM bank 1, flipped by quarter.
#define LAW_FACE_ATTR(x, y, pal) ((u8)((pal) | 0x08u \
    | ((u8)(x) != law_switch_x ? 0x20u : 0u) | ((u8)(y) != law_switch_y ? 0x40u : 0u)))
// The plain switch's attribute for the renderers (an altar's comes from
// law_lock_attr_at, in its state's colour); 0xFF elsewhere.
#define LAW_SWITCH_ATTR_OVERRIDE(x, y, tile) \
    (((tile) == BGT_SWITCH && LAW_FACE_AT(x, y)) ? LAW_FACE_ATTR(x, y, BGPAL_DOOR) : 0xFF)
// Uploads the face art for this room (switch, or the altar's WAX or WANE).
void dungeon_law_face_load(void) BANKED;

#endif

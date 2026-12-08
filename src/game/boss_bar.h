#ifndef GAME_BOSS_BAR_H
#define GAME_BOSS_BAR_H

#include "core/types.h"

// Overlay (mini)boss HP bar (#314): four OBJ cells at the top right of the
// playfield, 32 px of fill. Nine fill tiles live in OBJ VRAM bank 1 at
// 245..253, past the last bank-1 item tile (244).
#define BOSS_BAR_TILE   245
#define BOSS_BAR_PROP   0x0C // heart red (OBJ pal 4) | VRAM bank 1
#define BOSS_BAR_OAM_Y  18   // screen rows 2..9
#define BOSS_BAR_OAM_X  132  // screen columns 124..155

// 0 when hidden, else the fill in pixels (1..32). Doubles as the shown flag
// so the bar costs four WRAM bytes; the stack floor is that tight.
extern u8 boss_bar_on;
extern u8 boss_bar_hp;
// First OAM cell the bar drew into this frame, 0xFF when it did not draw.
extern u8 boss_bar_oam;

// The bar is the only enemy HP meter (#556): the WINDOW lane stays Will's.
// Room poll: idx is the live (mini)boss entity, or 0xFF to hide the bar.
// max is its max HP; 0 latches the HP first seen while the bar was hidden
// (the Bellwarden has no max-HP byte of its own).
void boss_bar_track(u8 idx, u8 max) BANKED;
// Corvin raven sight: the bar reads a regular enemy's real spawn HP.
void boss_bar_raven(u8 idx) BANKED;
// Writes the four cells at oam when they fit under entity_oam_cap.
u8 boss_bar_draw(u8 oam) BANKED;

#endif

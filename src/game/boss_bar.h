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
// so the bar costs three WRAM bytes; the stack floor is that tight.
extern u8 boss_bar_on;
extern u8 boss_bar_hp;
// First OAM cell the bar drew into this frame, 0xFF when it did not draw.
extern u8 boss_bar_oam;

// Room poll: idx is the live (mini)boss entity, or 0xFF to hide the bar.
void boss_bar_track(u8 idx) BANKED;
// Corvin raven sight: HUD lane reads a regular enemy. 1 when drawn.
u8 boss_bar_raven(u8 idx) BANKED;
// Writes the four cells at oam when they fit under entity_oam_cap.
u8 boss_bar_draw(u8 oam) BANKED;

#endif

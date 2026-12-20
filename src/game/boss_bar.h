#ifndef GAME_BOSS_BAR_H
#define GAME_BOSS_BAR_H

#include "core/types.h"

// Overlay (mini)boss HP bar (#314, #569): four OBJ cells at the top right
// of the playfield, a boss emblem then six gem pips that empty a half pip at
// a time (12 steps). Six tiles live in OBJ VRAM bank 1 at 245..250, past the
// last bank-1 item tile (244): the emblem, then the pip pairs showing 4, 3,
// 2, 1 and 0 half steps.
#define BOSS_BAR_TILE   245
#define BOSS_BAR_PROP   0x0C // heart red (OBJ pal 4) | VRAM bank 1
#define BOSS_BAR_OAM_Y  18   // screen rows 2..9
#define BOSS_BAR_OAM_X  132  // screen columns 124..155
#define BOSS_BAR_STEPS  12   // half pips: six pips over three cells

// 0 when hidden, else the fill in half pips (1..12). Doubles as the shown flag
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
// Writes the four cells at oam when they fit under entity_oam_cap.
u8 boss_bar_draw(u8 oam) BANKED;

// #1657: a hit that lands jolts the bar (sfx_impact.c, bank 55): its cells
// draw at boss_bar_y, BOSS_BAR_OAM_Y but for a few frames after a hit.
extern u8 boss_bar_y;
void boss_bar_jolt_start(void) BANKED;
void boss_bar_jolt_tick(void) BANKED;      // once a room frame

#endif

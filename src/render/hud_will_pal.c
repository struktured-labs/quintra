#pragma bank 34   /* pinned: banks 1-31 are full (CLAUDE.md) */

// The Will lane's colors in BG palette 5 (#1740). hud_will.c asks for a row
// only when it changes.

#include <gb/gb.h>

#include "core/types.h"
#include "game/run_state.h"
#include "render/hud.h"
#include "render/palette.h"

u8 hud_will_pal;           // will_pal row in BG palette 5

// Indexed by will_level 0..4, then the recast lock. The lock keeps lavender
// in color 2 for the pips (mastery is not locked); its trough is color 0.
static const u16 will_pal[6][4] = {
    { 0, BGR555(15, 12, 21), BGR555( 5,  2,  9), BGR555(24,  8, 31) },
    { 0, BGR555(31, 28, 31), BGR555( 9,  2, 11), BGR555(31, 10, 25) },
    { 0, BGR555(31, 30, 26), BGR555(11,  3,  3), BGR555(31, 15,  3) },
    { 0, BGR555(31, 31, 28), BGR555(11,  7,  0), BGR555(31, 27,  3) },
    { 0, BGR555(31, 31, 31), BGR555( 1,  9, 10), BGR555( 9, 31, 24) },
    { 0, BGR555( 5,  4,  7), BGR555(26, 20, 31), BGR555(10,  6, 13) },
};

void hud_will_palette_reset(void) BANKED {
    palette_bg_load(5, will_pal[0]);
    hud_will_pal = 0;
}

void hud_will_palette(u8 want) BANKED {
    // A lent slot stays the boss's; note the row so the lane does not ask
    // again every beat.
    if (!(hud_lent & HUD_LENT_WILL)) palette_bg_load(5, will_pal[want]);
    hud_will_pal = want;
}

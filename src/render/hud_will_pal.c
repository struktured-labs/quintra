#pragma bank 34   /* pinned: banks 1-31 are full (CLAUDE.md) */

// The Will lane's colors in BG palette 5 (#1740). hud_will.c asks for a row
// only when it changes.

#include <gb/gb.h>

#include "core/types.h"
#include "game/run_state.h"
#include "render/hud.h"
#include "render/palette.h"

u8 hud_will_pal;           // will_pal row in BG palette 5
static u8 pal_foreign;     // a BG Colossus owns palette 5 in this room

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
    pal_foreign = 0;
}

void hud_will_palette(u8 want) BANKED {
    const u16 *pal;
    if (pal_foreign) {
        hud_will_pal = want;   // so the lane does not ask again every beat
        return;
    }
    // Big BG-tile Colossi wear palette 5 and re-assert it every 8 ticks. Once
    // one has replaced the lane's colors, leave them alone: a load here would
    // flash the body.
    if (hud_will_pal != HUD_WILL_PAL_NONE && run_state_is_boss_room()
        && palette_bg_shadow[5][3] != will_pal[hud_will_pal][3]) {
        pal_foreign = 1;
        hud_will_pal = want;
        return;
    }
    pal = will_pal[want];
    palette_bg_load(5, pal);
    hud_will_pal = want;
}

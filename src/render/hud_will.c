#pragma bank 54

// Max-Will mastery strip (#1683, spec 2026-11-21-max-will-levels.md §3.5).
// The WINDOW row has no spare column, so the Will digit's own cell carries
// the four pips: the stored-tier digit on the left, the pips stacked on the
// right edge, L1 at the bottom. A level not reached yet is blank.
// While the MAX recast lock holds, a padlock replaces the digit. It is a
// shape on purpose: the BG-tile Colossi and Hexa own BG palette 5 (the Will
// lane's), so a dimmed palette alone does not survive in their arenas.

#include <gb/gb.h>

#include "core/types.h"
#include "render/hud.h"
#include "render/tiles.h"

// The HUD digits 0..4 (hud_tiles.c), one pixel to the left so columns 6..7
// are free. One byte per row: both bitplanes are the same (color 3).
static const u8 tier_glyph[HUD_WILL_LOCKED + 1][8] = {
    { 0, 0x70, 0x88, 0x88, 0x88, 0x88, 0x70, 0 },
    { 0, 0x20, 0x60, 0x20, 0x20, 0x20, 0x70, 0 },
    { 0, 0x70, 0x88, 0x08, 0x30, 0x40, 0xF8, 0 },
    { 0, 0x70, 0x88, 0x30, 0x08, 0x88, 0x70, 0 },
    { 0, 0x10, 0x30, 0x50, 0xF8, 0x10, 0x10, 0 },
    { 0x70, 0x88, 0x88, 0xF8, 0xD8, 0xD8, 0xF8, 0 },   // padlock
};

void hud_will_tile(u8 tier, u8 pips) BANKED {
    u8 buf[16];
    const u8 *src;
    u8 y, bits, row = 0;
    // Pips use the digit's ink (color 3), which every arena keeps bright. The
    // dark locked lane has a lavender color 2 for them instead (in a boss
    // room that is the body's shade, so they sit back until the lock ends).
    u8 locked = tier >= HUD_WILL_LOCKED;
    src = tier_glyph[locked ? HUD_WILL_LOCKED : tier];
    for (y = 0; y < 8; ++y) {
        bits = src[y];
        buf[row] = bits;
        // Pips on rows 6, 4, 2, 0.
        if (!(y & 1) && (u8)(pips + (y >> 1)) >= 4) {
            bits |= 0x03;
            if (!locked) buf[row] = bits;
        }
        ++row;
        buf[row++] = bits;
    }
    VBK_REG = 0;
    set_bkg_data(HUD_WILL_TIER, 1, buf);
}

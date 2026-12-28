#pragma bank 54

// The Will lane's first cell: the stored-tier digit or the padlock, with the
// mastery pips (#1683), in the style the lane asks for (#1740, hud_will.c).

#include <gb/gb.h>

#include "core/types.h"
#include "render/hud.h"
#include "render/tiles.h"

// The HUD digits 0..4 (hud_tiles.c), one pixel to the left so columns 6..7
// are free. One byte per row.
static const u8 tier_glyph[HUD_WILL_LOCKED + 1][8] = {
    { 0, 0x70, 0x88, 0x88, 0x88, 0x88, 0x70, 0 },
    { 0, 0x20, 0x60, 0x20, 0x20, 0x20, 0x70, 0 },
    { 0, 0x70, 0x88, 0x08, 0x30, 0x40, 0xF8, 0 },
    { 0, 0x70, 0x88, 0x30, 0x08, 0x88, 0x70, 0 },
    { 0, 0x10, 0x30, 0x50, 0xF8, 0x10, 0x10, 0 },
    { 0x70, 0x88, 0x88, 0xF8, 0xD8, 0xD8, 0xF8, 0 },   // padlock
};

void hud_will_tile(u8 tier, u8 pips, u8 style) BANKED {
    u8 buf[16];
    const u8 *src = tier_glyph[tier];
    u8 y, lo, hi, row = 0;
    // Pips use the digit's ink (color 3), which every arena keeps bright. The
    // dark locked lane has a lavender color 2 for them instead (in a boss
    // room that is the body's shade, so they sit back until the lock ends).
    u8 locked = tier == HUD_WILL_LOCKED;
    if (!hud_live) return;
    for (y = 0; y < 8; ++y) {
        if (style == TIER_HOP) {
            // One pixel up, over a glowing line where it stood.
            hi = y < 7 ? src[y + 1] : 0;
            lo = y == 7 ? 0xF8 : hi;
        } else {
            lo = hi = src[y];
            if (style == TIER_INVERT) lo = hi = (u8)(lo ^ 0xF8);
        }
        // Pips on rows 6, 4, 2, 0.
        if (!(y & 1) && (u8)(pips + (y >> 1)) >= 4) {
            hi |= 0x03;
            if (!locked) lo |= 0x03;
        }
        // On palette 7 (hud_lent.c) the ink is gold, a hop's glow steel.
        if (hud_lent & HUD_LENT_WILL) {
            u8 ink = lo & hi;
            if (locked) ink |= hi;             // the pips, colour 2 already
            lo &= (u8)~ink;
            hi = ink;
        }
        buf[row++] = lo;
        buf[row++] = hi;
    }
    VBK_REG = 0;
    set_bkg_data(HUD_WILL_TIER, 1, buf);
}

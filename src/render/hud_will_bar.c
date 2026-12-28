#pragma bank 62   /* roomy; bank 41 is at its floor (#1814) */

// The Will bar's three cells (#1740). hud_will.c decides what to show; this
// composes it and uploads the cells whose pixels changed.

#include <gb/gb.h>

#include "core/types.h"
#include "game/powerup.h"
#include "render/hud.h"
#include "render/tiles.h"

static u8 cell_lo[3], cell_hi[3];   // interior rows now in each cell

// The bar is 23 pixels wide: a frame on columns 0 and 22, HUD_BAR_STEPS between.
static const u8 bar_tile[3] = { HUD_WILL_BAR_L, HUD_WILL_BAR_M, HUD_WILL_BAR_R };
static const u8 bar_side[3]  = { 0x80, 0x00, 0x02 };
static const u8 bar_inner[3] = { 0x7F, 0xFF, 0xFC };
static const u8 left_bits[8] = { 0, 0x80, 0xC0, 0xE0, 0xF0, 0xF8, 0xFC, 0xFE };

// The first n of the bar's columns, as cell c's byte.
static u8 columns(u8 n, u8 c) {
    c <<= 3;
    if (n <= c) return 0;
    n -= c;
    return n > 7 ? 0xFF : left_bits[n];
}

// On palette 7 (hud_lent.c): the bright ink is gold, the trough black, the
// frame and glint steel; a locked fill is steel.
static void lent_ink(u8 *buf, u8 n, u8 look) {
    u8 lo;
    for (; n; n -= 2, buf += 2) {
        lo = buf[0];
        if (look & HUD_BAR_LOCKED) { buf[1] = 0; continue; }
        if (look & HUD_BAR_SOLID) { buf[1] = lo; buf[0] = 0; continue; }
        buf[0] = (u8)(lo & (u8)~buf[1]);
        buf[1] &= lo;
    }
}

void hud_will_bar(u8 fill, u8 glint, u8 look, u8 all) BANKED {
    u8 buf[16];
    u8 c, k, lo, hi, lit, white;
    if (!hud_live) return;
    VBK_REG = 0;
    for (c = 0; c < 3; ++c) {
        lit = columns((u8)(fill + 1), c);
        lo = lit | bar_side[c];
        hi = bar_inner[c];
        if (look & HUD_BAR_LOCKED) hi &= lit;
        white = 0;
        if (glint != HUD_BAR_NO_GLINT)
            white = columns((u8)(glint + 3), c) & (u8)~columns(glint, c) & lit;
        // The leading edge, while there is still room to grow.
        if (fill && fill < HUD_BAR_STEPS && (fill >> 3) == c)
            white |= (u8)(0x80 >> (fill & 7));
        hi &= (u8)~white;
        if (!all && lo == cell_lo[c] && hi == cell_hi[c]) continue;
        cell_lo[c] = lo;
        cell_hi[c] = hi;
        if (look & HUD_BAR_SOLID) {
            lo = bar_side[c] | bar_inner[c];
            for (k = 0; k < 16; k += 2) { buf[k] = lo; buf[k + 1] = 0; }
        } else {
            buf[0] = buf[12] = bar_inner[c];   // rounded frame, rows 0 and 6
            buf[1] = buf[13] = buf[14] = buf[15] = 0;
            for (k = 2; k < 12; k += 2) { buf[k] = lo; buf[k + 1] = hi; }
        }
        if (hud_lent & HUD_LENT_WILL) lent_ink(buf, 16, look);
        set_bkg_data(bar_tile[c], 1, buf);
        // The right cell shares its tile with the Aegis charge pips.
        if (c == 2) powerup_pips_loaded = 0xFF;
    }
}

// Rows 1..5 of one cell; the frame rows above and below never change.
static void step_cell(u8 c, u8 lo, u8 hi, u8 look) {
    u8 buf[10];
    u8 *p = buf;
    cell_lo[c] = lo;
    cell_hi[c] = hi;
    *p++ = lo; *p++ = hi;
    *p++ = lo; *p++ = hi;
    *p++ = lo; *p++ = hi;
    *p++ = lo; *p++ = hi;
    *p++ = lo; *p = hi;
    if (hud_lent & HUD_LENT_WILL) lent_ink(buf, 10, look);
    vmemcpy((u8 *)0x9002 + ((u16)bar_tile[c] << 4), buf, 10);
}

void hud_will_bar_step(u8 fill, u8 look) BANKED {
    u8 c = fill >> 3;
    u8 bit = fill & 7;
    u8 before = left_bits[bit];
    u8 lit = bit == 7 ? 0xFF : left_bits[(u8)(bit + 1)];
    u8 hi = bar_inner[c];
    if (!hud_live) return;
    VBK_REG = 0;
    if (look & HUD_BAR_LOCKED) hi &= lit;
    // The leading edge is the new column, unless the bar is full.
    if (fill < HUD_BAR_STEPS) hi &= (u8)~(lit ^ before);
    step_cell(c, (u8)(lit | bar_side[c]), hi, look);
    // The old edge stood in the cell before.
    if (!bit) step_cell((u8)(c - 1), 0xFF, bar_inner[(u8)(c - 1)], look);
    if (c == 2) powerup_pips_loaded = 0xFF;
}

#pragma bank 4   // pinned: beside palette_vblank.c
// See page_panel.h. Moved out of rush_build.c (#1748).
#include <gb/gb.h>
#include <gb/cgb.h>

#include "core/types.h"
#include "game/rush_gift.h"
#include "render/page_panel.h"
#include "render/palette.h"
#include "render/tiles.h"

static const u8 arrow_tile[16] = {
    0x00,0x00, 0x30,0x30, 0x38,0x38, 0x3C,0x3C,
    0x3C,0x3C, 0x38,0x38, 0x30,0x30, 0x00,0x00
};

// Moved from rush_build.c (#1824).
static const u16 panel_pal[7][4] = {
    { BGR555(7, 3, 1), BGR555(16, 9, 2), BGR555(31, 22, 6), BGR555(31, 30, 22) },
    { BGR555(0, 4, 7), BGR555(2, 11, 15), BGR555(6, 26, 27), BGR555(28, 31, 31) },
    { BGR555(5, 1, 10), BGR555(13, 5, 21), BGR555(24, 12, 31), BGR555(31, 29, 31) },
    { BGR555(8, 1, 2), BGR555(17, 3, 4), BGR555(31, 9, 8), BGR555(31, 28, 25) },
    { PAGE_NAVY, BGR555(14, 8, 2), BGR555(26, 18, 4), BGR555(31, 26, 10) },
    { BGR555(5, 1, 10), BGR555(13, 5, 21), BGR555(24, 12, 31), BGR555(31, 25, 8) },
    { BGR555(7, 3, 1), BGR555(16, 9, 2), BGR555(31, 22, 6), BGR555(31, 23, 5) },
};

void page_palettes(void) BANKED {
    u8 i;
    for (i = 0; i < 7u; ++i) palette_bg_load((u8)(i + 1u), panel_pal[i]);
}

static u8 *page_map(void) {
    return (LCDC_REG & LCDCF_BG9C00) ? (u8 *)0x9C00 : (u8 *)0x9800;
}

void page_frame(u8 pal) BANKED {
    rush_gift_frame(pal);
    VBK_REG = 0;
    set_bkg_data(PAGE_T_ARROW, 1, arrow_tile);
}

void page_paint(u8 x, u8 y, u8 w, u8 attr) BANKED {
    u8 row[20];
    u8 i;
    for (i = 0; i < w; ++i) row[i] = attr;
    VBK_REG = 1;
    set_tiles(x, y, w, 1, page_map(), row);
    VBK_REG = 0;
}

void page_tiles(u8 x, u8 y, u8 w, const u8 *row) BANKED {
    VBK_REG = 0;
    set_tiles(x, y, w, 1, page_map(), row);
}

static void hline(u8 x0, u8 x1, u8 y, u8 left, u8 mid, u8 right) {
    u8 row[20];
    u8 x, n = 0;
    row[n++] = left;
    for (x = (u8)(x0 + 1u); x < x1; ++x) row[n++] = mid;
    row[n++] = right;
    VBK_REG = 0;
    set_tiles(x0, y, n, 1, page_map(), row);
}

void page_panel(u8 x0, u8 y0, u8 x1, u8 y1, u8 pal) BANKED {
    u8 h = (u8)(y1 - y0 - 1u);
    VBK_REG = 1;
    fill_bkg_rect(x0, y0, (u8)(x1 - x0 + 1u), (u8)(h + 2u), pal);
    VBK_REG = 0;
    hline(x0, x1, y0, PAGE_T_TL, PAGE_T_HT, PAGE_T_TR);
    fill_bkg_rect(x0, (u8)(y0 + 1u), 1, h, PAGE_T_VL);
    fill_bkg_rect(x1, (u8)(y0 + 1u), 1, h, PAGE_T_VR);
    hline(x0, x1, y1, PAGE_T_BL, PAGE_T_HB, PAGE_T_BR);
}

void page_label(u8 x, u8 y, const char *text) BANKED {
    u8 row[20];
    u8 n = 0;
    while (text[n] && n < 20u) {
        u8 c = (u8)text[n];
        // text.c's '+' mark; the page's owner draws it once (text_plus).
        row[n] = (c == '+') ? HUD_OFFER_HEAL : PAGE_FONT(c);
        ++n;
    }
    if (!n) return;
    VBK_REG = 0;
    set_tiles(x, y, n, 1, page_map(), row);
}

// text_u16's 16-bit divisions cost a page a quarter frame a number.
void page_number(u8 x, u8 y, u8 v) BANKED {
    u8 row[2];
    row[0] = 0;
    while (v > 9u) { v = (u8)(v - 10u); ++row[0]; }
    if (row[0]) ++row[0];      // font_min: tile 0 is blank, 1 is '0'
    row[1] = (u8)(v + 1u);
    VBK_REG = 0;
    set_tiles(x, y, 2, 1, page_map(), row);
}

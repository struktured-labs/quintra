// The framed menu pages' shared drawing (#1748): the ruled title row, tinted
// panels, tile text and the lit-row arrow. Used by the Boss Rush build screen
// (rush_build.c) and class select (class_select_page.c). BG tiles 96..107 are
// scratch: every room, title and class select loads its own over them.
//
// Text is capitals, digits, spaces and '+', written a row at a time: the
// console prints a character at a time and takes a page over a frame. A
// string in the caller's bank is not mapped here, so callers in another bank
// pass a RAM buffer.
#ifndef QUINTRA_RENDER_PAGE_PANEL_H
#define QUINTRA_RENDER_PAGE_PANEL_H

#include <gb/gb.h>
#include "core/types.h"

#define PAGE_T_TL    96u     // rush_gift.c's dress_tiles
#define PAGE_T_TR    97u
#define PAGE_T_BL    98u
#define PAGE_T_BR    99u
#define PAGE_T_HT   100u
#define PAGE_T_HB   101u
#define PAGE_T_VL   102u
#define PAGE_T_VR   103u
#define PAGE_T_GEM  105u
#define PAGE_T_ARROW 107u    // over the results ladder's ring

// BG palettes 1..7 of the Boss Rush build screen, Records and Boss Rush's
// records. Colour 0 is the panel's floor, 1 and 2 the frame's inner and outer
// line, 3 the text; the _GOLD ones are the same panel with gold text.
#define PAGE_PAL_BROWN       1u
#define PAGE_PAL_TEAL        2u
#define PAGE_PAL_PURPLE      3u
#define PAGE_PAL_RED         4u
#define PAGE_PAL_GOLD        5u   // on the page's navy: title rule, button names
#define PAGE_PAL_PURPLE_GOLD 6u
#define PAGE_PAL_BROWN_GOLD  7u
#define PAGE_NAVY BGR555(2, 1, 6)
void page_palettes(void) BANKED;

// font_min, loaded at tile 0: space, 0-9, A-Z.
#define PAGE_FONT(c) ((u8)((c) < '0' ? 0 : (c) < 'A' ? (c) - '0' + 1 : (c) - 'A' + 11))

// Frame tiles, arrow and the ruled title row in BG palette `pal`; every
// sprite parked. LCD off or behind the veil.
void page_frame(u8 pal) BANKED;
// A frame round (x0, y0)..(x1, y1), every cell in BG palette `pal`.
void page_panel(u8 x0, u8 y0, u8 x1, u8 y1, u8 pal) BANKED;
// One attribute across w cells of row y.
void page_paint(u8 x, u8 y, u8 w, u8 attr) BANKED;
// w tiles of row y from RAM.
void page_tiles(u8 x, u8 y, u8 w, const u8 *row) BANKED;
void page_label(u8 x, u8 y, const char *text) BANKED;
// 0..99, right-aligned on columns x and x + 1.
void page_number(u8 x, u8 y, u8 v) BANKED;

#endif

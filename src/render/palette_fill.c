#pragma bank 63
// One BG palette over the whole visible map. Moved out of bank 14, which is
// at its floor; every caller is a page being drawn, so a far call is fine.

#include <gb/gb.h>
#include <gb/cgb.h>

#include "core/types.h"
#include "render/palette.h"

void palette_bg_fill_attrs(u8 slot) BANKED {
    u8 row[20];
    u8 x, y;
    u8 *map = (LCDC_REG & LCDCF_BG9C00) ? (u8 *)0x9C00 : (u8 *)0x9800;
    slot &= 7;
    for (x = 0; x < 20; ++x) row[x] = slot;
    VBK_REG = 1;
    // set_bkg_tiles honors the console's global font tile offset, which is
    // correct for glyph IDs but corrupts raw attribute zeroes. set_tiles uses
    // the explicit map address and writes the palette bytes verbatim.
    for (y = 0; y < 18; ++y) set_tiles(0, y, 20, 1, map, row);
    VBK_REG = 0;
}

#pragma bank 41
// Folding Star bloom and laser cells (#1291).
//
// These five BG tiles used to be the Mire Heart's root atlas, drawn on the
// wall and crystal palettes: the ghost cell showed as a black square and a
// hot vein as a thin line cut into dark wedges, which read as corrupted
// graphics. Each tile is now composed over the room's own floor tile and
// drawn on the floor palette, so the cell is floor with a tendril on it:
// a dim bead for a ghost cell; for a hot cell a dark tendril with a bright
// centre glint and a soft shadow edge. The dark-and-bright body is exactly
// the band the hit test uses (fold_bloom.c on_vein, fold_laser.c):
// diagonal |x - y| <= 1 or |x + y - 7| <= 1, laser rows or columns 2..5.
//
// Floor palette indices: 0 is the darkest shade, 1 a dark mid-tone, 3 the
// lightest (scripts/test_fold_star_art.py checks that on every stage).
#include <gb/gb.h>

#include "core/types.h"
#include "render/fold_art.h"
#include "render/tiles.h"

BANKREF(fold_art_load)

// Per tile, pixels set to colour 0, colour 1 and colour 3 (bit 7 = x 0).
// Every other pixel keeps the floor tile. Generated from the grids shown.
static const u8 fold_masks[FOLD_ART_TILES * 3][8] = {
    // ghost (slot 55, every kind)
    //   ........
    //   ........
    //   ...11...
    //   ..1111..
    //   ..1111..
    //   ...11...
    //   ........
    //   ........
    { 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00 },
    { 0x00, 0x00, 0x18, 0x3C, 0x3C, 0x18, 0x00, 0x00 },
    { 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00 },
    // E-W laser band (56)
    //   ........
    //   11111111
    //   00000000
    //   33333333
    //   33333333
    //   00000000
    //   11111111
    //   ........
    { 0x00, 0x00, 0xFF, 0x00, 0x00, 0xFF, 0x00, 0x00 },
    { 0x00, 0xFF, 0x00, 0x00, 0x00, 0x00, 0xFF, 0x00 },
    { 0x00, 0x00, 0x00, 0xFF, 0xFF, 0x00, 0x00, 0x00 },
    // N-S laser band (57)
    //   .103301.
    //   .103301.
    //   .103301.
    //   .103301.
    //   .103301.
    //   .103301.
    //   .103301.
    //   .103301.
    { 0x24, 0x24, 0x24, 0x24, 0x24, 0x24, 0x24, 0x24 },
    { 0x42, 0x42, 0x42, 0x42, 0x42, 0x42, 0x42, 0x42 },
    { 0x18, 0x18, 0x18, 0x18, 0x18, 0x18, 0x18, 0x18 },
    // NW-SE vein (58)
    //   301.....
    //   0301....
    //   10301...
    //   .10301..
    //   ..10301.
    //   ...10301
    //   ....1030
    //   .....103
    { 0x40, 0xA0, 0x50, 0x28, 0x14, 0x0A, 0x05, 0x02 },
    { 0x20, 0x10, 0x88, 0x44, 0x22, 0x11, 0x08, 0x04 },
    { 0x80, 0x40, 0x20, 0x10, 0x08, 0x04, 0x02, 0x01 },
    // NE-SW vein (59)
    //   .....103
    //   ....1030
    //   ...10301
    //   ..10301.
    //   .10301..
    //   10301...
    //   0301....
    //   301.....
    { 0x02, 0x05, 0x0A, 0x14, 0x28, 0x50, 0xA0, 0x40 },
    { 0x04, 0x08, 0x11, 0x22, 0x44, 0x88, 0x10, 0x20 },
    { 0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80 },
};

void fold_art_load(void) BANKED {
    u8 floor_tile[16], out[16];
    u8 t, y;
    VBK_REG = 0;
    get_bkg_data(BGT_FLOOR, 1, floor_tile);
    for (t = 0; t < FOLD_ART_TILES; ++t) {
        const u8 *c0 = fold_masks[t * 3];
        const u8 *c1 = fold_masks[t * 3 + 1];
        const u8 *c3 = fold_masks[t * 3 + 2];
        for (y = 0; y < 8; ++y) {
            u8 any = (u8)(c0[y] | c1[y] | c3[y]);
            out[y * 2]     = (u8)((floor_tile[y * 2] & (u8)~any) | c1[y] | c3[y]);
            out[y * 2 + 1] = (u8)((floor_tile[y * 2 + 1] & (u8)~any) | c3[y]);
        }
        set_bkg_data((u8)(BGT_COLOSSUS_VOID + t), 1, out);
    }
}

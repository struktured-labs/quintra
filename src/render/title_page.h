// The way off a full-screen page of the title's (#1815, #1824): the Rift
// Index, Records and Boss Rush's records, which use every palette and most
// sprites. The page that comes next lifts the veil.
#ifndef QUINTRA_RENDER_TITLE_PAGE_H
#define QUINTRA_RENDER_TITLE_PAGE_H

#include <gb/gb.h>
#include "core/types.h"

// Black: no sprites, every cell on tile 0 of bank 0 and palette 0.
void title_page_leave(void) BANKED;
// title_page_leave, then the title's own colours and hero props: title.c draws
// its text and heroes and calls lcd_veil_down_sprites().
void title_page_restore(void) BANKED;

// A Colossus's portrait out of the Rift Index's art (rift_index.c): stage
// 0..8, twelve sprites from OAM `oam` and OBJ tile `tile`, its corner on cell
// (x, y), in OBJ palette `pal`, which it loads.
void rift_portrait(u8 s, u8 oam, u8 tile, u8 x, u8 y, u8 pal) BANKED;

#endif

#pragma bank 63   /* pinned: beside rift_index.c */
// See title_page.h.
#include <gb/gb.h>
#include <gb/cgb.h>
#include <gbdk/console.h>

#include "core/types.h"
#include "render/lcd_veil.h"
#include "render/palette.h"
#include "render/title_page.h"

void title_page_leave(void) BANKED {
    u8 i;
    lcd_veil_up();
    for (i = 0; i < 40u; ++i) move_sprite(i, 0, 0);
    palette_bg_fill_attrs(0);
    cls();
}

void title_page_restore(void) BANKED {
    static const u16 title_pal[4] = {
        BGR555(1, 0, 5), BGR555(6, 2, 14), BGR555(20, 8, 26), BGR555(30, 30, 31)
    };
    u8 i;
    title_page_leave();
    palette_obj_cache_title();
    for (i = 0; i < 8u; ++i) {
        palette_bg_load(i, title_pal);
        palette_obj_load(i, obj_pal_cache[i]);
    }
    for (i = 0; i < 20u; ++i) set_sprite_prop(i, (u8)((i >> 2) + 1u));
}

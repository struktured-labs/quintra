#pragma bank 18   // moved from bank 44 (beside class_select.c) to make room for #2101
// CHOOSE YOUR VESSEL's page (#1748), in the Boss Rush build screen's frames
// (page_panel.h): the hero list with win counts and the mode on its edge, the
// portrait over five stats with icons, and the kit panel in the hero's own
// colour, with the epithet and vow on its edges.
//
//   row 0       ruled title
//   rows 1..9   list (columns 0..12) and portrait and stats (13..19)
//   rows 10..16 kit
//   row 17      controls
//
// The frames and fixed colours are drawn once, on entry; a cursor move
// rewrites only the cells that change (class_select_page.c).
#include <gb/gb.h>
#include <gb/cgb.h>
#include <gbdk/console.h>

#include "core/types.h"
#include "game/duel.h"
#include "game/class_select.h"
#include "render/crown_tiles.h"
#include "render/page_panel.h"
#include "render/palette.h"
#include "render/text.h"
#include "render/tiles.h"

BANKREF(class_select_page_dress)

#define STATS 5u

// Item icons (tiles_copy_gift_icon ids) and labels, HP MP AT DF SP: Iron
// Heart, Mana Gem, Powerstone, Tough Skin, Speed Ring, with their gift
// colours (rush_gift.c) on the OBJ slots the portrait and crowns leave free.
static const u8 stat_icon[STATS] = { 20, 25, 22, 23, 21 };
static const char stat_name[STATS][3] = { "HP", "MP", "AT", "DF", "SP" };
static const u8 stat_pal[STATS] = { 0, 2, 5, 6, 7 };
// The bullet and muzzle tiles: every room loads its own over them.
static const u8 stat_tile[STATS] = {
    SPR_BULLET, SPR_BULLET_B, SPR_FX_MUZZLE, SPR_FX_IMPACT, SPR_ENEMY_SKELETON
};
static const u8 stat_oam[STATS] = { 4, 6, 7, 8, 9 };   // 5 is the crown
static const u16 stat_col[STATS][3] = {
    { BGR555(31, 22, 22), BGR555(12, 1, 3),  BGR555(30, 6, 8)   },
    { BGR555(26, 26, 31), BGR555(5, 3, 14),  BGR555(14, 12, 31) },
    { BGR555(31, 28, 14), BGR555(14, 4, 1),  BGR555(31, 14, 4)  },
    { BGR555(30, 26, 18), BGR555(10, 6, 2),  BGR555(22, 15, 8)  },
    { BGR555(26, 31, 31), BGR555(3, 8, 16),  BGR555(10, 22, 31) },
};

// The label cells of each kit row, in gold.
static const u8 kit_label_w[CS_KIT_ROWS] = { 4, 1, 1, 4, 6 };

// This bank's words, through RAM: page_panel.c is in another.
static void word(u8 x, u8 y, const char *s) {
    char buf[21];
    u8 n = 0;
    while (s[n]) { buf[n] = s[n]; ++n; }
    buf[n] = 0;
    page_label(x, y, buf);
}

void class_select_page_dress(void) BANKED {
    u8 i;
    u8 art[16];
    page_frame(CS_PAL_GOLD);
    // The '+' mark's tile, under the title.
    gotoxy(1, 0); text_plus();
    page_paint(0, 0, 20, CS_PAL_GOLD);
    word(1, 0, "CHOOSE YOUR VESSEL");
    duel_page_line();

    page_panel(0, 1, CS_LIST_X1, 9, CS_PAL_BODY);
    word(2, 1, "HEROES");
    page_paint(2, 1, 6, CS_PAL_LAVENDER);
    word(2, 9, "SEL ");
    page_paint(2, 9, 3, CS_PAL_GOLD);
    page_panel(13, 1, 19, 9, CS_PAL_STATS);
    page_panel(0, 10, 19, CS_VOW_Y, CS_PAL_KIT);
    for (i = 0; i < CS_KIT_ROWS; ++i)
        page_paint(1, (u8)(CS_KIT_Y + i), kit_label_w[i], CS_PAL_KIT_GOLD);

    page_paint(0, 17, 20, CS_PAL_LAVENDER);
    page_paint(1, 17, 2, CS_PAL_GOLD);    // "A", or "LR" on Solmar's kit
    page_paint(12, 17, 1, CS_PAL_GOLD);

    for (i = 0; i < STATS; ++i) {
        u8 y = (u8)(CS_STAT_Y + i);
        u8 id = stat_icon[i];
        u8 tile = stat_tile[i];
        u8 oam = stat_oam[i];
        word(15, y, stat_name[i]);
        tiles_copy_gift_icon(id, art);
        set_sprite_data(tile, 1, art);
        set_sprite_tile(oam, tile);
        set_sprite_prop(oam, stat_pal[i]);
        move_sprite(oam, 14u * 8u + 6u, (u8)(y * 8u + 16u));
    }
}

// Halve every channel.
#define HALF(c) ((u16)(((c) >> 1) & 0x3DEFu))

void class_select_page_palettes(void) BANKED {
    static const u16 stats_bg[4] = {
        BGR555(5, 1, 10), BGR555(13, 5, 21), BGR555(24, 12, 31), BGR555(31, 29, 31)
    };
    u16 c = obj_pal_cache[1][1];       // the hero's body colour
    u16 h = HALF(c), q = HALF(h);
    u8 i, k, slot;
    for (i = 0; i < 4; ++i) bg_pal_cache[CS_PAL_STATS][i] = stats_bg[i];
    for (slot = CS_PAL_KIT; slot <= CS_PAL_KIT_GOLD; ++slot) {
        bg_pal_cache[slot][0] = q;
        bg_pal_cache[slot][1] = h;
        bg_pal_cache[slot][2] = c;
        bg_pal_cache[slot][3] = slot == CS_PAL_KIT
            ? BGR555(31, 31, 31) : BGR555(31, 25, 6);
    }
    for (i = 0; i < STATS; ++i) {
        slot = stat_pal[i];
        obj_pal_cache[slot][0] = 0;
        for (k = 0; k < 3u; ++k) obj_pal_cache[slot][k + 1u] = stat_col[i][k];
    }
}

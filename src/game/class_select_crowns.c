#pragma bank 27
// CLASS_SELECT crown tiles, the hero list rows with win counts, and the
// selected-hero head sprite. Lives in a roomy bank so class-select and meta
// stay above the 256-byte emergency floor.

#include <gb/gb.h>

#include "core/types.h"
#include "game/class_select.h"
#include "game/solmar.h"
#include "game/sram.h"
#include "render/crown_tiles.h"
#include "render/page_panel.h"
#include "render/palette.h"
#include "content.h"

#include "game/twin_spark_art.h"
#define T_SPARK 120u              // BG bank 1
// Easy: simple 3-point gold crown (GPT Image 2.6 Sunburst, quantized 8x8).
// Normal: jeweled crown, gold points and a ruby cluster (royal palette).
static const u8 crown_tiles[2][16] = {
    {0x08,0x2A,0x08,0x7F,0x00,0x7F,0x00,0x7F,0x00,0x3E,0x00,0x00,0x00,0x00,0x00,0x00},
    {0x00,0xAA,0x00,0xFF,0x5A,0xFF,0x3C,0xFF,0x81,0x7E,0x66,0x18,0x00,0x00,0x00,0x00},
};

// Pixels right of the 16x16 preview origin, and pixels to lift the 8x8
// crown. Lift 4 puts the Easy band on the first preview row (1px overlap
// with ear/crest/antenna tips; the taller Normal jewel overlaps 1px more).
static const u8 crown_ox[CROWN_SLOTS]   = { 4, 4, 3, 4, 4, 4 };
static const u8 crown_lift[CROWN_SLOTS] = { 4, 4, 4, 4, 4, 4 };


// Same metal/ruby as the BG gold/royal slots, but color 0 is transparent.
static const u16 crown_obj_gold[4] = {
    0,
    BGR555(12,  8,  2),
    BGR555(22, 16,  4),
    BGR555(31, 25,  6),
};
static const u16 crown_obj_royal[4] = {
    0,
    BGR555(12,  8,  2),
    BGR555(31, 25,  6),
    BGR555(31,  6,  8),
};

void class_select_arm_crown_pals(void) BANKED {
    u8 i;
    for (i = 0; i < 4; ++i) {
        obj_pal_cache[CS_PAL_OBJ_GOLD][i] = crown_obj_gold[i];
        obj_pal_cache[CS_PAL_OBJ_ROYAL][i] = crown_obj_royal[i];
    }
}

void class_select_load_crowns(void) BANKED {
    set_sprite_data(SPR_CROWN_EASY, 2, crown_tiles[0]);
    VBK_REG = 1;
    set_bkg_data(T_SPARK, 1, twin_spark_art);
    VBK_REG = 0;
    sram_meta_hero_trophies(class_select_hero_wins, class_select_hero_tier);
}

void class_select_hide_head_crown(void) BANKED {
    move_sprite(SPR_CROWN_OBJ, 0, 0);
}

void class_select_place_head_crown(u8 sx, u8 sy) BANKED {
    u8 id = class_select_cursor;
    u8 tile, pal;
    if (id >= CROWN_SLOTS || !class_select_hero_wins[id]) {
        class_select_hide_head_crown();
        return;
    }
    if (class_select_hero_tier[id] >= CROWN_TIER_NORMAL) {
        tile = SPR_CROWN_NORMAL;
        pal = CS_PAL_OBJ_ROYAL;
    } else {
        tile = SPR_CROWN_EASY;
        pal = CS_PAL_OBJ_GOLD;
    }
    set_sprite_tile(SPR_CROWN_OBJ, tile);
    set_sprite_prop(SPR_CROWN_OBJ, pal);
    move_sprite(SPR_CROWN_OBJ,
                (u8)(sx + crown_ox[id]),
                (u8)(sy - crown_lift[id]));
}

void twin_spark_put(u8 x, u8 y, u8 pal) BANKED {
    u8 t = T_SPARK, a = (u8)(0x08u | pal);
    set_bkg_tiles(x, y, 1, 1, &t);
    VBK_REG = 1;
    set_bkg_tiles(x, y, 1, 1, &a);
    VBK_REG = 0;
}

// One list row: the lit row's mark, the name, the win count flush right.
void class_select_list_row(u8 i) BANKED {
    u8 row[CS_LIST_X1 - 1u];
    u8 y = i == SOLMAR_CURSOR ? SOLMAR_ROW : (u8)(3u + i);
    u8 lit = i == class_select_cursor;
    u8 wins = class_select_hero_wins[i];
    u8 n = 0;
    const char *name = i == SOLMAR_CURSOR ? "SOLMAR" : classes[i].name;
    row[n++] = lit ? PAGE_T_GEM : 0u;
    while (*name && n <= 7u) {
        u8 c = (u8)*name++;
        if (c >= 'a') c = (u8)(c - 32u);
        row[n++] = PAGE_FONT(c);
    }
    while (n < sizeof(row)) row[n++] = 0;
    if (wins) {
        if (wins >= 100) row[8] = (u8)(wins / 100u + 1u);
        if (wins >= 10) row[9] = (u8)((wins / 10u) % 10u + 1u);
        row[10] = (u8)(wins % 10u + 1u);
        page_paint(9, y, 3, class_select_hero_tier[i] >= CROWN_TIER_NORMAL
            ? CS_PAL_ROYAL : CS_PAL_GOLD);
    }
    page_tiles(1, y, sizeof(row), row);
    page_paint(1, y, 1, CS_PAL_GOLD);
    page_paint(2, y, 7u, lit ? CS_PAL_ACCENT : CS_PAL_LAVENDER);
    // The twin spark (#1915) beside Solmar's crown: gold for Normal, pale for Easy.
    if (i == SOLMAR_CURSOR && (n = sram_meta_duel(0)) != 0)
        twin_spark_put(8, y, n >= CROWN_TIER_NORMAL ? CS_PAL_GOLD : CS_PAL_LAVENDER);
}

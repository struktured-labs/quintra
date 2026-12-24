#pragma bank 55
// The Boss Rush build screen's tiles, colours and sprites (see rush_build.h).
// Bank 17 (rush_gift.c) and bank 39 (boss_rush.c) had no room for it.
//
// Scratch VRAM as in rush_gift.c: BG tiles 96..107 hold the frame and marks,
// OBJ tiles 0..19 the class atlas, whose slots after the portrait's take the
// seven icons. room_enter reloads all of it.
#include <gb/gb.h>
#include <gb/cgb.h>
#include <gbdk/console.h>

#include "core/types.h"
#include "game/player.h"
#include "game/room.h"
#include "game/rush_build.h"
#include "game/rush_gift.h"
#include "render/class_palettes.h"
#include "render/palette.h"
#include "render/solmar_art.h"
#include "render/text.h"
#include "render/tiles.h"

#define T_TL    96u     // rush_gift.c's dress_tiles
#define T_TR    97u
#define T_BL    98u
#define T_BR    99u
#define T_HT   100u
#define T_HB   101u
#define T_VL   102u
#define T_VR   103u
#define T_GEM  105u
#define T_ARROW 107u    // over the results ladder's ring, unused here

#define NAVY BGR555(2, 1, 6)

// Each panel has its own tint, so colour 0 is the panel's floor, 1 and 2 the
// frame's inner and outer line, 3 the text.
#define PR_TEXT  0u
#define PR_HERO  1u
#define PR_STATS 2u
#define PR_KIT   3u
#define PR_OPT   4u
#define PR_GOLD  5u   // title rule, button names, the lit option's bar
#define PR_SLOT  6u   // A / B / + marks and the kit's gold text
#define PR_NAME  7u   // hero name, on the hero's tint

static const u16 reveal_bg_pal[7][4] = {
    { BGR555(7, 3, 1), BGR555(16, 9, 2), BGR555(31, 22, 6), BGR555(31, 30, 22) },
    { BGR555(0, 4, 7), BGR555(2, 11, 15), BGR555(6, 26, 27), BGR555(28, 31, 31) },
    { BGR555(5, 1, 10), BGR555(13, 5, 21), BGR555(24, 12, 31), BGR555(31, 29, 31) },
    { BGR555(8, 1, 2), BGR555(17, 3, 4), BGR555(31, 9, 8), BGR555(31, 28, 25) },
    { NAVY, BGR555(14, 8, 2), BGR555(26, 18, 4), BGR555(31, 26, 10) },
    { BGR555(5, 1, 10), BGR555(13, 5, 21), BGR555(24, 12, 31), BGR555(31, 25, 8) },
    { BGR555(7, 3, 1), BGR555(16, 9, 2), BGR555(31, 22, 6), BGR555(31, 23, 5) },
};

// The five starter weapons share one steel-and-gold set.
static const u16 starter_pal[4] = {
    0, BGR555(31, 29, 18), BGR555(12, 6, 2), BGR555(26, 15, 4)
};

static const u8 arrow_tile[16] = {
    0x00,0x00, 0x30,0x30, 0x38,0x38, 0x3C,0x3C,
    0x3C,0x3C, 0x38,0x38, 0x30,0x30, 0x00,0x00
};

static u8 *build_map(void) {
    return (LCDC_REG & LCDCF_BG9C00) ? (u8 *)0x9C00 : (u8 *)0x9800;
}

// One attribute across w cells of row y (VRAM bank 1).
static void paint(u8 x, u8 y, u8 w, u8 attr) {
    u8 row[20];
    u8 i;
    for (i = 0; i < w; ++i) row[i] = attr;
    VBK_REG = 1;
    set_tiles(x, y, w, 1, build_map(), row);
    VBK_REG = 0;
}

static void hline(u8 x0, u8 x1, u8 y, u8 left, u8 mid, u8 right) {
    u8 row[20];
    u8 x, n = 0;
    row[n++] = left;
    for (x = (u8)(x0 + 1u); x < x1; ++x) row[n++] = mid;
    row[n++] = right;
    VBK_REG = 0;
    set_tiles(x0, y, n, 1, build_map(), row);
}

// font_min, loaded at tile 0: space, 0-9, A-Z.
static u8 font_tile(char c) {
    if (c < '0') return 0;
    return (u8)(c < 'A' ? c - '0' + 1 : c - 'A' + 11);
}

// Capitals, digits and spaces, written as one row of tiles. The console
// prints a character at a time, and this page's labels alone took it over a
// frame; the page must be up before an early A press.
static void label(u8 x, u8 y, const char *text) {
    u8 row[20];
    u8 n = 0;
    while (text[n] && n < 20u) { row[n] = font_tile(text[n]); ++n; }
    VBK_REG = 0;
    set_tiles(x, y, n, 1, build_map(), row);
}

// 0..99, right-aligned on columns x and x + 1. text_u16's 16-bit divisions
// cost this page a quarter frame a number.
static void number(u8 x, u8 y, u8 v) {
    u8 row[2];
    row[0] = 0;
    while (v > 9u) { v = (u8)(v - 10u); ++row[0]; }
    if (row[0]) ++row[0];      // font_min: tile 0 is blank, 1 is '0'
    row[1] = (u8)(v + 1u);
    VBK_REG = 0;
    set_tiles(x, y, 2, 1, build_map(), row);
}

// A framed panel with its tint, and its label set into the top edge.
static void panel(u8 x0, u8 y0, u8 x1, u8 y1, u8 pal, const char *name) {
    u8 h = (u8)(y1 - y0 - 1u);
    VBK_REG = 1;
    fill_bkg_rect(x0, y0, (u8)(x1 - x0 + 1u), (u8)(h + 2u), pal);
    VBK_REG = 0;
    hline(x0, x1, y0, T_TL, T_HT, T_TR);
    fill_bkg_rect(x0, (u8)(y0 + 1u), 1, h, T_VL);
    fill_bkg_rect(x1, (u8)(y0 + 1u), 1, h, T_VR);
    hline(x0, x1, y1, T_BL, T_HB, T_BR);
    label((u8)(x0 + 2u), y0, name);
}

// One 8x8 icon: its art in OBJ tile `tile`, its own palette `pal`, at OAM
// column `ox` on text row y.
static void small_icon(u8 oam, u8 tile, u8 pal, u8 id, u8 ox, u8 y) {
    u8 art[16];
    tiles_copy_gift_icon(id, art);
    set_sprite_data(tile, 1, art);
    if (id < 5u) palette_obj_load(pal, starter_pal);
    else rush_gift_palette(pal, id);
    set_sprite_tile(oam, tile);
    set_sprite_prop(oam, pal);
    move_sprite(oam, ox, (u8)(y * 8u + 16u));
}

void rush_build_text(u8 x, u8 y, const char *text) BANKED { label(x, y, text); }

void rush_build_option(u8 line, const char *text, u8 lit) BANKED {
    u8 row[18];
    u8 i, n = 6;
    u8 y = (u8)(RUSH_BUILD_OPT_Y + line);
    row[0] = lit ? T_GEM : 0u;
    for (i = 0; i < RUSH_OPT_LABEL; ++i) row[i + 1u] = font_tile(text[i]);
    row[5] = row[17] = lit ? T_ARROW : 0u;
    for (; i < RUSH_OPT_LABEL + RUSH_OPT_VALUE; ++i) row[n++] = font_tile(text[i]);
    VBK_REG = 0;
    set_tiles(1, y, 18, 1, build_map(), row);
    // Only a row whose light changed is painted again.
    i = lit ? PR_GOLD : PR_OPT;
    VBK_REG = 1;
    n = (u8)(get_bkg_tile_xy(1, y) & 7u);
    if (n != i) {
        for (n = 0; n < 18u; ++n) row[n] = i;
        if (lit) row[5] = PR_GOLD | 0x20u;      // the left arrow, mirrored
        set_tiles(1, y, 18, 1, build_map(), row);
    }
    VBK_REG = 0;
}

void rush_build_dress(void) BANKED {
    u8 i;
    rush_gift_frame(PR_GOLD);
    for (i = 0; i < 7u; ++i) palette_bg_load((u8)(i + 1u), reveal_bg_pal[i]);
    VBK_REG = 0;
    set_bkg_data(T_ARROW, 1, arrow_tile);
    paint(3, 0, 14, PR_GOLD);

    panel(0, 1, 9, 5, PR_HERO, "VESSEL");
    paint(RUSH_BUILD_NAME_X, RUSH_BUILD_NAME_Y, 8, PR_NAME);
    panel(10, 1, 19, 5, PR_STATS, "STATS");
    label(12, 2, "HP");
    gotoxy(16, 2); text_write("/");
    label(12, 3, "ATK");
    label(12, 4, "DEF");

    panel(0, 6, 19, 11, PR_KIT, "STARTING KIT");
    paint(2, 6, 12, PR_SLOT);
    label(3, 11, "SELECT  REROLL");
    paint(3, 11, 6, PR_SLOT);
    VBK_REG = 1;
    fill_bkg_rect(1, RUSH_BUILD_KIT_Y, 1, RUSH_KIT_ROWS, PR_SLOT);
    VBK_REG = 0;

    panel(0, 12, 19, RUSH_BUILD_NOTE_Y, PR_OPT, "OPTIONS");
    paint(0, RUSH_BUILD_HINT_Y, 20, PR_TEXT);
    paint(1, RUSH_BUILD_HINT_Y, 1, PR_GOLD);
}

void rush_build_hero(const u8 *kit) BANKED {
    // OBJ palette 1 is the portrait's.
    static const u8 kit_pal[RUSH_KIT_ROWS] = { 0, 2, 3, 4 };
    static const u8 stat_icon[3] = { 20, 22, 23 };   // heart, power, skin
    u8 i, y, tile;
    u8 base = (u8)(SPR_CLASS_BASE + (u8)((player.class_id < 5u ? player.class_id : 0u)
        * SPR_CLASS_STRIDE));
    number(14, 2, player.hp);
    number(17, 2, player.hp_max);
    number(17, 3, player.atk);
    number(17, 4, player.def);

    // The last hero's icons sit on this one's art (the caller parked them).
    if (!palette_veil) tiles_load_all_class_sprites();
    // Solmar alone has no slot in the atlas.
    if (PLAYER_IS_SOLMAR) solmar_preview_load(base);
    // A kit's relics can start the run at the marked tier.
    if (room_appearance_tier >= 2) gear_art_load(room_appearance_tier, 1);
    class_palette_load_hero(player.class_id, room_appearance_tier, 0);
    for (i = 0; i < 4; ++i) {
        set_sprite_tile(i, (u8)(base + i));
        set_sprite_prop(i, 1);
    }
    tile = (u8)(base + 4u);
    for (i = 0; i < RUSH_KIT_ROWS; ++i, ++tile) {
        if (tile >= 20u) tile = 0;
        y = (u8)(RUSH_BUILD_KIT_Y + i);
        if (kit[i] == RUSH_KIT_NONE) { label(1, y, " "); continue; }
        if (i < 2u) label(1, y, i ? "B" : "A");
        else { gotoxy(1, y); text_write("+"); }
        small_icon((u8)(4u + i), tile, kit_pal[i], kit[i], 32, y);
    }
    for (i = 0; i < 3u; ++i, ++tile) {
        // Its own statement: with 2 + i in the same call, SDCC 4.5.1 indexed
        // the table by that sum and every stat wore another's icon.
        u8 id = stat_icon[i];
        if (tile >= 20u) tile = 0;
        // Three pixels short of its column, clear of the label.
        small_icon((u8)(8u + i), tile, (u8)(5u + i), id, 93, (u8)(2u + i));
    }
    for (i = 0; i < 4; ++i)
        move_sprite(i, (u8)(40u + ((i & 1u) ? 8u : 0u)),
            (u8)(32u + ((i & 2u) ? 8u : 0u)));
}

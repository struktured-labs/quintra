#pragma bank 63   /* pinned: beside its art, render/rift_index_art.c */
// The Rift Index (#1815): the hidden stage select, a 3 by 3 grid of the nine
// Colossi's faces. title_cheat.c has the code that opens it, title.c the page
// switch.
//
//   rows 0..12  the grid: 4x3-tile portraits between shared lines, the
//               heading set into its top line
//   rows 13..14 stage and Colossus
//   rows 16..17 the build line, controls
//
// Eight BG palettes do not hold nine stages and the frames. One portrait a
// row is made of sprites (12 each, 4 on a line), so every stage has its own:
// BG 1..6 and OBJ 1..3. BG 0 is the lines and text, BG 7 the chosen cell.
//
// The page opens and closes behind the veil. A move, with the LCD on, writes
// two frames, two lines of text and two palettes: slots 0..4 through the
// VBlank heal (palette_bg_defer), the rest by writers that wait for STAT.
#include <gb/gb.h>
#include <gb/cgb.h>
#include <gbdk/console.h>

#include "audio/music.h"
#include "audio/sfx.h"
#include "core/types.h"
#include "content.h"
#include "game/lore_text.h"
#include "game/title.h"
#include "input/input.h"
#include "render/lcd_veil.h"
#include "render/page_panel.h"
#include "render/palette.h"
#include "render/rift_index_art.h"

#define PAL_LINE  0u
#define PAL_GOLD  7u
#define BANK1     0x08u          // attribute: tile from VRAM bank 1
#define T_LINES   72u            // BG bank 1, after the six portraits' 72
#define T_OBJ     40u            // OBJ 40..75: clear of the title's heroes
#define GRID_X    2u
#define GRID_Y    0u
#define HEAD_X    5u             // "RIFT INDEX", ten cells of row 0

#define NAVY BGR555(2, 1, 6)
static const u16 line_pal[4] = {
    NAVY, BGR555(7, 4, 13), BGR555(12, 9, 20), BGR555(28, 27, 31)
};
static const u16 gold_pal[2][4] = {      // the chosen frame's pulse
    { NAVY, BGR555(17, 9, 2), BGR555(31, 22, 6),  BGR555(31, 28, 12) },
    { NAVY, BGR555(26, 16, 4), BGR555(31, 31, 20), BGR555(31, 28, 12) },
};
// Palette slot of each stage; 0x80: sprites. The dark ones, whose cell shows
// the page's navy behind them.
#define SPR 0x80u
static const u8 slot_of[9] = { SPR | 1u, 1, 2, 3, 4, SPR | 2u, 5, 6, SPR | 3u };
static const u8 boss_x[9] = { 5, 4, 5, 5, 6, 5, 5, 4, 4 };   // centred names

static u8 cursor;
static u8 still;                 // passes with no direction down, up to 2
static u8 pulse;

static u8 cell_x(u8 s) { return (u8)(GRID_X + 1u + (u8)(s % 3u) * 5u); }
static u8 cell_y(u8 s) { return (u8)(GRID_Y + 1u + (u8)((u8)(s / 3u) << 2)); }

// A string of this bank's, centred on columns x..19-x, the rest of them
// cleared: page_panel.c is in another bank, so it goes through RAM.
static void centred(u8 x, u8 y, const char *text) {
    u8 row[20];
    u8 i, n = 0;
    while (text[n]) ++n;
    for (i = 0; i < 20u; ++i) row[i] = 0;
    for (i = 0; i < n; ++i) row[(u8)((u8)((20u - n) >> 1) + i)] = PAGE_FONT((u8)text[i]);
    page_tiles(x, y, (u8)(20u - (u8)(x << 1)), row + x);
}

static void colours(u8 s, u8 lit) {
    u8 slot = slot_of[s];
    if (slot & SPR) palette_obj_load((u8)(slot & 7u), rift_pal[s][lit]);
    else palette_bg_load(slot, rift_pal[s][lit]);
}

// The lines round cell s, in palette `pal`.
static void frame(u8 s, u8 pal) {
    u8 x = (u8)(cell_x(s) - 1u), y = (u8)(cell_y(s) - 1u), i;
    pal |= BANK1;
    if (s >= 3u) page_paint(x, y, 6, pal);
    // Round the heading, which is gold and stays.
    else if (s != 1u) page_paint(s ? 15u : GRID_X, y, 3, pal);
    page_paint(x, (u8)(y + 4u), 6, pal);
    for (i = 1; i < 4u; ++i) {
        page_paint(x, (u8)(y + i), 1, pal);
        page_paint((u8)(x + 5u), (u8)(y + i), 1, pal);
    }
}

static void names(void) {
    centred(0, 13, stage_names[cursor]);
    centred(0, 14, "");
    gotoxy(boss_x[cursor], 14);
    boss_card_draw(cursor, 0);
}

static void draw_lines(void) {
    u8 row[16];
    u8 x, y, k;
    for (y = 0; y < 13u; ++y) {
        for (x = 0; x < 16u; ++x) {
            k = (u8)(x % 5u);
            if (y & 3u) row[x] = k ? 0u : T_LINES;
            else if (k) row[x] = T_LINES + 1u;
            else row[x] = (u8)(T_LINES + 2u + (y ? (y == 12u ? 6u : 3u) : 0u)
                + (x ? (x == 15u ? 2u : 1u) : 0u));
        }
        page_tiles(GRID_X, (u8)(GRID_Y + y), 16, row);
        page_paint(GRID_X, (u8)(GRID_Y + y), 16, PAL_LINE);
        if (y & 3u) for (x = 0; x < 4u; ++x)
            page_paint((u8)(GRID_X + x * 5u), (u8)(GRID_Y + y), 1, PAL_LINE | BANK1);
        else page_paint(GRID_X, (u8)(GRID_Y + y), 16, PAL_LINE | BANK1);
    }
}

static void draw_portraits(void) {
    u8 row[4];
    u8 s, i, j, x, y, slot, tile = 0, obj = 0;
    for (s = 0; s < 9u; ++s) {
        slot = slot_of[s];
        x = cell_x(s);
        y = cell_y(s);
        if (slot & SPR) {
            set_sprite_data((u8)(T_OBJ + obj), RIFT_ART_TILES, rift_tiles[s]);
            for (i = 0; i < RIFT_ART_TILES; ++i, ++obj) {
                set_sprite_tile(obj, (u8)(T_OBJ + obj));
                set_sprite_prop(obj, (u8)(slot & 7u));
                move_sprite(obj, (u8)((u8)((u8)(x + (i & 3u)) << 3) + 8u),
                    (u8)((u8)((u8)(y + (i >> 2)) << 3) + 16u));
            }
        } else {
            VBK_REG = 1;
            set_bkg_data(tile, RIFT_ART_TILES, rift_tiles[s]);
            VBK_REG = 0;
            for (i = 0; i < 3u; ++i) {
                for (j = 0; j < 4u; ++j) row[j] = tile++;
                page_tiles(x, (u8)(y + i), 4, row);
                page_paint(x, (u8)(y + i), 4, (u8)(slot | BANK1));
            }
        }
        colours(s, 0);
    }
}

void title_cheat_begin(void) BANKED {
    u8 i;
    static const char left[] = "FORBIDDEN", right[] = "RIFT PATH";
    cursor = 0;
    pulse = 0;
    palette_obj_pending_commit = 0;      // the title's, if still running
    lcd_veil_up();
    cls();
    page_frame(PAL_GOLD);                // parks every sprite
    for (i = 0; i < 18u; ++i) page_paint(0, i, 20, PAL_LINE);
    // Down the margins: a page that should not be read.
    for (i = 0; i < 9u; ++i) {
        u8 t = PAGE_FONT((u8)left[i]);
        page_tiles(1, (u8)(i + 2u), 1, &t);
        t = PAGE_FONT((u8)right[i]);
        page_tiles(18, (u8)(i + 2u), 1, &t);
    }
    VBK_REG = 1;
    set_bkg_data(T_LINES, 11, rift_line_tiles);
    VBK_REG = 0;
    centred(0, 0, "");                   // page_frame's title rule
    draw_lines();
    centred(HEAD_X, 0, "RIFT INDEX");
    page_paint(HEAD_X, 0, 10, PAL_GOLD);
    draw_portraits();
    page_paint(0, 13, 20, PAL_GOLD);
    centred(0, 16, "STAGE READY BUILD");
    centred(0, 17, "A CHOOSE   B CLOSE");
    page_paint(1, 17, 1, PAL_GOLD);
    page_paint(12, 17, 1, PAL_GOLD);
    palette_bg_load(PAL_LINE, line_pal);
    palette_bg_load(PAL_GOLD, gold_pal[0]);
    colours(0, 1);
    frame(0, PAL_GOLD);
    names();
    lcd_veil_down_sprites();
    still = 0;                           // an UP held on from the way in
}

// Once a frame from title_draw: the chosen frame breathes.
void title_cheat_draw(void) BANKED {
    if (input_keys & (J_UP | J_DOWN | J_LEFT | J_RIGHT)) still = 0;
    else if (still < 2u) ++still;
    ++pulse;
    if (!(pulse & 15u)) palette_bg_load(PAL_GOLD, gold_pal[(pulse >> 4) & 1u]);
}

static void move_to(u8 to) {
    palette_bg_defer = 1;
    colours(cursor, 0);
    frame(cursor, PAL_LINE);
    cursor = to;
    colours(cursor, 1);
    palette_bg_defer = 0;
    frame(cursor, PAL_GOLD);
    names();
    sfx_play_cue(SFX_CUE_CURSOR);
}

// The title's colours and heroes (title.c): its art is still in VRAM.
static void restore_title(void) {
    static const u16 title_pal[4] = {
        BGR555(1, 0, 5), BGR555(6, 2, 14), BGR555(20, 8, 26), BGR555(30, 30, 31)
    };
    u8 i;
    palette_obj_cache_title();
    for (i = 0; i < 8u; ++i) {
        palette_bg_load(i, title_pal);
        palette_obj_load(i, obj_pal_cache[i]);
    }
    for (i = 0; i < 20u; ++i) set_sprite_prop(i, (u8)((i >> 2) + 1u));
}

// Off the page: black, no portraits, every cell back on tile 0 of bank 0 and
// palette 0. The next page (or title.c) lifts the veil.
static void leave(void) {
    u8 i;
    lcd_veil_up();
    for (i = 0; i < 40u; ++i) move_sprite(i, 0, 0);
    palette_bg_fill_attrs(0);
    cls();
}

// LEFT and RIGHT go through all nine in order, round from 9 to 1. UP and DOWN
// stay in their column. `pressed` is edges, so a held direction moves once. A
// contact that opens for a frame, going down or coming up, is the same press:
// a new one needs two passes with every direction up.
screen_id_t title_cheat_tick(u8 pressed) BANKED {
    u8 to = cursor;
    if (pressed & J_RIGHT) to = to == 8u ? 0u : (u8)(to + 1u);
    else if (pressed & J_LEFT) to = to ? (u8)(to - 1u) : 8u;
    else if (pressed & J_DOWN) to = to >= 6u ? (u8)(to - 6u) : (u8)(to + 3u);
    else if (pressed & J_UP) to = to < 3u ? (u8)(to + 6u) : (u8)(to - 3u);
    else if (pressed & J_B) {
        sfx_play_cue(SFX_CUE_CANCEL);
        leave();
        restore_title();
        return SCREEN_TITLE;
    } else if (pressed & (J_A | J_START)) {
        title_stage_warp = cursor;
        sfx_play(SFX_HEART);
        music_stop();
        leave();
        return SCREEN_CLASS_SELECT;
    } else return SCREEN_SELF;
    if (still < 2u) return SCREEN_SELF;
    move_to(to);
    return SCREEN_SELF;
}

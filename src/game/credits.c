#pragma bank 42   /* pinned: banks 1-31 are full (CLAUDE.md) */
// Credits roll (#1277): after the animated ending (Void Lord, or the Hexa
// coda), a vertical scroll of console-font text over a dark sky, then the
// results page. MUSIC_VICTORY keeps playing from victory_enter.
//
// The 32-row BG map is a ring: SCY scrolls it, and each row is cleared and
// (if the roll has a line there) written just before it scrolls into view.
// GBDK's console can only address rows 0-17, so lines go straight to the map
// as tile ids: font_min's own encoding table for letters, digits and space,
// text_glyph's scratch tiles for '-' and '!'.
//
// State lives in the ending's borrowed scratch (spawn_reach.h), which the
// ending no longer needs once ending_stop() has run: no WRAM of its own.
#include <gb/gb.h>
#include <gb/cgb.h>
#include <gbdk/console.h>
#include <gbdk/font.h>

#include "core/types.h"
#include "game/credits.h"
#include "game/ending.h"
#include "game/spawn_reach.h"
#include "render/palette.h"
#include "render/text.h"
#include "render/tiles.h"

#define cr_scroll     (*(u16 *)(SCRATCH_ENDING + 2))  // px scrolled
#define cr_next_row   (SCRATCH_ENDING[4])            // next ring row to fill
#define cr_font_base  (SCRATCH_ENDING[5])
#define cr_hold       (SCRATCH_ENDING[6])            // frames held at the end

#define CR_VIEW_ROWS  18u
#define CR_FIRST_ROW  CR_VIEW_ROWS     // line 0 starts just below the view
// text_glyph's scratch tiles start at HUD_OFFER_HEAL: '-' is mark 4, '!' 7.
#define CR_GLYPH_DASH (HUD_OFFER_HEAL + 4)
#define CR_GLYPH_BANG (HUD_OFFER_HEAL + 7)

// One entry a line: the row (counted from the roll's start) and its text.
// No commas or parentheses: the font has neither.
typedef struct { u8 row; const char *text; } credit_line_t;
static const credit_line_t lines[] = {
    {  0, "QUINTRA" },
    {  4, "A GAME BY" },
    {  6, "STRUKTURED LABS" },
    { 11, "DESIGN DIRECTION" },
    { 12, "AND PROGRAMMING" },
    { 14, "CARMELO PICCIONE" },
    { 15, "STRUKTURED" },
    { 20, "BUILT WITH" },
    { 22, "GBDK-2020 AND SDCC" },
    { 27, "WEB PLAYER" },
    { 29, "WASMBOY" },
    { 36, "THANKS FOR PLAYING!" },
};
#define CR_LINES (sizeof(lines) / sizeof(lines[0]))
#define CR_LAST_ROW 36u
// The roll stops with the last line on screen row 8 (of 0..17).
#define CR_END_SCROLL ((u16)(CR_FIRST_ROW + CR_LAST_ROW - 8u) * 8u)
#define CR_HOLD_FRAMES 180u

static const u16 credits_palette[4] = {
    BGR555( 1,  1,  5),    // 0: night sky
    BGR555( 6,  8, 14),
    BGR555(16, 20, 26),
    BGR555(31, 31, 24),    // 3: cream text (font colour 3)
};

static const u8 no_attrs[20] = { 0 };

static u8 tile_of(char c) {
    if (c == '-') return CR_GLYPH_DASH;
    if (c == '!') return CR_GLYPH_BANG;
    return (u8)(cr_font_base + font_min[2 + ((u8)c & 0x7F)]);
}

// Clear ring row `ring` and write the roll's line for absolute row `abs`.
static void fill_row(u8 abs) {
    u8 buf[20];
    u8 i, ring = (u8)(abs & 31u);
    const char *text = 0;
    u8 blank = tile_of(' ');
    for (i = 0; i < 20; ++i) buf[i] = blank;
    if (abs >= CR_FIRST_ROW) {
        u8 r = (u8)(abs - CR_FIRST_ROW);
        for (i = 0; i < CR_LINES; ++i)
            if (lines[i].row == r) { text = lines[i].text; break; }
    }
    if (text) {
        u8 n = 0, x;
        while (text[n]) ++n;
        x = (u8)((20u - n) >> 1);
        for (i = 0; i < n; ++i) buf[x + i] = tile_of(text[i]);
    }
    set_bkg_tiles(0, ring, 20, 1, buf);
}

// Fill every ring row up to one below the view's bottom edge.
static void fill_ahead(void) {
    u8 want = (u8)((cr_scroll >> 3) + CR_VIEW_ROWS);   // <= 64: no wrap
    while (cr_next_row <= want) {
        fill_row(cr_next_row);
        ++cr_next_row;
    }
}

void credits_start(void) BANKED {
    u8 i;
    font_t f;
    ending_stop();
    DISPLAY_OFF;
    VBK_REG = 0;
    HIDE_WIN;
    // Before font_init(), which turns the LCD back on (#1713).
    palette_bg_load(0, credits_palette);
    font_init();
    f = font_load(font_min);
    font_set(f);
    cr_font_base = ((pmfont_handle)f)->first_tile;
    // The ending's art may have reused the punctuation tiles: upload '-'
    // and '!' again (each draws one cell at the cursor, cleared below).
    text_glyph_have = 0;
    gotoxy(0, 0);
    text_glyph('-');
    text_glyph('!');
    // The whole 32-row ring: palette 0, tile bank 0 (fill_attrs covers
    // only the 20x18 view, and the ending left bank-1 attributes below it).
    for (i = 0; i < 32; ++i) {
        VBK_REG = 1;
        set_bkg_tiles(0, i, 20, 1, no_attrs);
        VBK_REG = 0;
        fill_row((u8)(i + 64u));     // abs rows 64..95 carry no line: blank
    }
    ending_frame = 0;
    cr_scroll = 0;
    cr_hold = 0;
    cr_next_row = 0;
    fill_ahead();
    SCX_REG = 0;
    SCY_REG = 0;
    SHOW_BKG;
    DISPLAY_ON;
}

u8 credits_step(u8 keys, u8 pressed) BANKED {
    // START skips after the ending's guard, so the START that skipped the
    // ending cannot also skip the roll.
    if ((pressed & J_START) && ending_frame >= ENDING_SKIP_GUARD) return 1;
    ++ending_frame;
    if (cr_scroll < CR_END_SCROLL) {
        // One pixel every other frame; holding A rolls a pixel a frame.
        if ((keys & J_A) || (ending_frame & 1)) ++cr_scroll;
        fill_ahead();
    } else if (++cr_hold >= CR_HOLD_FRAMES) {
        return 1;
    }
    SCY_REG = (u8)cr_scroll;
    return 0;
}

void credits_stop(void) BANKED {
    SCY_REG = 0;
    ending_frame = 0;
}

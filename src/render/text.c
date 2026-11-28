#pragma bank 14

#include <gbdk/console.h>
#include <stdio.h>

#include "render/text.h"
#include "render/tiles.h"

// GBDK's font_min maps only the space, the digits and the letters; every
// punctuation mark printed as a blank. "SEL+B" read "SEL B" (#280),
// "HP 14/14" read "HP 14 14", and no sentence had its full stop (#290).
// The marks the game's strings use are drawn here from scratch BG tiles at
// the console cursor. The scratch tiles are the nine shop-offer HUD glyphs
// (40..48): every return to play reloads the HUD atlas, which is also what
// restores the hearts the font overwrote.
#define TEXT_GLYPH_TILE HUD_OFFER_HEAL
#define TEXT_GLYPHS 9

// Marks whose tile is already in VRAM. loop_switch clears it on every
// screen change (the HUD reclaims these tiles in play). Uploading on every
// character made a redraw with the LCD on measurably slower.
u16 text_glyph_have;

// Returns 1 when c was drawn; 0 lets the caller fall back to the font.
u8 text_glyph(char c) BANKED {
    static const char marks[TEXT_GLYPHS] = {
        '+', ':', '=', '/', '-', '.', '?', '!', '>'
    };
    // Both bit planes carry the same row, like the font. Stored whole so a
    // mark costs no more to draw than the old '+' did.
    static const u8 glyphs[TEXT_GLYPHS][16] = {
        { 0x00, 0x00, 0x18, 0x18, 0x18, 0x18, 0x7E, 0x7E, 0x7E, 0x7E, 0x18, 0x18, 0x18, 0x18, 0x00, 0x00 },   // +
        { 0x00, 0x00, 0x18, 0x18, 0x18, 0x18, 0x00, 0x00, 0x00, 0x00, 0x18, 0x18, 0x18, 0x18, 0x00, 0x00 },   // :
        { 0x00, 0x00, 0x00, 0x00, 0x7E, 0x7E, 0x00, 0x00, 0x00, 0x00, 0x7E, 0x7E, 0x00, 0x00, 0x00, 0x00 },   // =
        { 0x02, 0x02, 0x06, 0x06, 0x0C, 0x0C, 0x18, 0x18, 0x30, 0x30, 0x60, 0x60, 0x40, 0x40, 0x00, 0x00 },   // /
        { 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x7E, 0x7E, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00 },   // -
        { 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x18, 0x18, 0x18, 0x18, 0x00, 0x00 },   // .
        { 0x3C, 0x3C, 0x66, 0x66, 0x06, 0x06, 0x0C, 0x0C, 0x18, 0x18, 0x00, 0x00, 0x18, 0x18, 0x00, 0x00 },   // ?
        { 0x18, 0x18, 0x18, 0x18, 0x18, 0x18, 0x18, 0x18, 0x18, 0x18, 0x00, 0x00, 0x18, 0x18, 0x00, 0x00 },   // !
        { 0x60, 0x60, 0x30, 0x30, 0x18, 0x18, 0x0C, 0x0C, 0x18, 0x18, 0x30, 0x30, 0x60, 0x60, 0x00, 0x00 },   // >
    };
    u8 i, tile, x, y;
    u16 bit;
    for (i = 0; i < TEXT_GLYPHS; ++i) if (marks[i] == c) break;
    if (i == TEXT_GLYPHS) return 0;
    tile = (u8)(TEXT_GLYPH_TILE + i);
    bit = (u16)1 << i;
    x = posx();
    y = posy();
    if (!(text_glyph_have & bit)) {
        set_bkg_data(tile, 1, glyphs[i]);
        text_glyph_have |= bit;
    }
    set_bkg_tiles(x, y, 1, 1, &tile);
    gotoxy((u8)(x + 1), y);
    return 1;
}

// '+' keeps its original, uncached routine and its original cost. Several
// headless tests count exact frames from boot to the first room, and the
// title and class-select text sit within a few hundred cycles of a frame
// edge, so this hot path stays as close to the old one as it can.
void text_plus(void) BANKED {
    static const u8 plus[16] = {
        0x00,0x00, 0x18,0x18, 0x18,0x18, 0x7E,0x7E,
        0x7E,0x7E, 0x18,0x18, 0x18,0x18, 0x00,0x00
    };
    u8 tile = TEXT_GLYPH_TILE;
    u8 x = posx(), y = posy();
    set_bkg_data(TEXT_GLYPH_TILE, 1, plus);
    set_bkg_tiles(x, y, 1, 1, &tile);
    gotoxy((u8)(x + 1), y);
}

void text_putc(char c) NONBANKED {
    // One test sends letters and spaces straight to the font: only '!'..'@'
    // (punctuation and digits) look further.
    if ((u8)(c - '!') < 0x20) {
        if (c == '+') { text_plus(); return; }
        if ((c < '0' || c > '9') && text_glyph(c)) return;
    }
    putchar(c);
}

void text_write(const char *text) NONBANKED {
    while (*text) text_putc(*text++);
}

void text_u16(u16 value) BANKED {
    u16 place = 10000;
    u8 emitted = 0;
    while (place > 1) {
        u8 digit = (u8)(value / place);
        if (digit || emitted) {
            putchar((u8)('0' + digit));
            emitted = 1;
        }
        value = (u16)(value % place);
        place /= 10;
    }
    putchar((u8)('0' + value));
}

void text_digit(u8 value) BANKED {
    putchar((u8)('0' + (value % 10)));
}

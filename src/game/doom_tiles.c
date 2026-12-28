#pragma bank 59
// The Doom Strike's moving tiles (#1906). See doom_tiles.h.
#include <gb/gb.h>

#include "core/types.h"
#include "game/doom_tiles.h"
#include "game/hexa_boss.h"
#include "render/palette.h"
#include "render/tiles.h"

// A drop of light that spreads and fades, 8x8, four frames: the set pixels.
// The first three are white; the last is the field's darker blue.
static const u8 ripple[4][8] = {
    { 0x00, 0x00, 0x00, 0x18, 0x18, 0x00, 0x00, 0x00 },
    { 0x00, 0x00, 0x18, 0x24, 0x24, 0x18, 0x00, 0x00 },
    { 0x00, 0x18, 0x24, 0x42, 0x42, 0x24, 0x18, 0x00 },
    { 0x18, 0x24, 0x42, 0x81, 0x81, 0x42, 0x24, 0x18 }
};

static void ward(u8 id, u8 frame) {
    u8 buf[16];
    u8 i, b;
    for (i = 0; i < 8; ++i) {
        b = ripple[frame][i];
        buf[(u8)(i << 1)] = b;
        buf[(u8)((i << 1) + 1)] = frame == 3 ? (u8)~b : 0xFF;
    }
    VBK_REG = 1;
    set_bkg_data(id, 1, buf);
    VBK_REG = 0;
}

static void wards(u8 age) {
    u8 f = (u8)(age >> 3) & 3;
    ward(DOOM_WARD_TILE, f);
    ward(DOOM_WARD_TILE + 1, (u8)(f + 2) & 3);
}

// Colour 1 in bars three pixels wide on colour 2, one pixel further each call.
static void hatch(u8 age) {
    u8 buf[16];
    u8 i, s = (u8)(age >> 2) & 7, b = 0xE0;
    for (; s; --s) b = (u8)((b >> 1) | (b << 7));
    for (i = 0; i < 16; i += 2) {
        buf[i] = b;
        buf[(u8)(i + 1)] = (u8)~b;
        b = (u8)((b << 1) | (b >> 7));
    }
    VBK_REG = 0;
    set_bkg_data(BGT_FLOOR, 1, buf);
}

// Every arena's floor is the one flat tile, colour 2 (test_doom_tiles.py).
void doom_tiles_floor(void) BANKED {
    static const u8 flat[16] = {
        0, 0xFF, 0, 0xFF, 0, 0xFF, 0, 0xFF, 0, 0xFF, 0, 0xFF, 0, 0xFF, 0, 0xFF
    };
    if (hexa_boss_active) return;
    VBK_REG = 0;
    set_bkg_data(BGT_FLOOR, 1, flat);
}

// ------------------------------------------------------------ colours

// The danger floor throbs (#1737, #1906): every 32 ticks it flares to a hot
// orange and dies to a dark ember. Under two flares a second: this one is the
// whole screen. The safe cells' breath is the opposite: no snap, cool.
static u16 sink(u16 c, u8 h) {
    u8 r = (u8)c & 31, g = (u8)(c >> 5) & 31, b = (u8)(c >> 10) & 31;
    u8 k = (u8)(32 - h);
    r = (u8)(r - (u8)(((u16)r * h) >> 6));
    return (u16)(r | ((u16)(((u16)g * k) >> 5) << 5)
        | ((u16)(((u16)b * k) >> 5) << 10));
}
// The bars that march over it.
#define HATCH BGR555(13, 2, 0)

void doom_tiles_glow(u16 *c, u8 age) BANKED {
    u8 k, h = (u8)((u8)(age >> 2) & 7) * 3;      // 0..21 of 32
    if (hexa_boss_active) {
        for (k = 0; k < 3; ++k) c[k] = sink(c[k], h);
        return;
    }
    c[1] = HATCH;
    c[2] = sink(c[2], h);
    hatch(age);
}

// Through the omen they breathe (#1737, #1906): deep to bright and back, an
// even step every 8 ticks, a breath a second, while light ripples through
// their own tiles (above). No blink and no hue change, so it invites
// where the amber warns. Colour 3 holds still: a room draw that took the slot
// shows there (boss_doom_tick).
#define CALM_LEVELS 5
static const u16 calm[CALM_LEVELS][4] = {
    { BGR555(1,  3,  8), BGR555(1,  7, 14), BGR555( 3, 13, 22), CALM_TOP },
    { BGR555(1,  4,  9), BGR555(2,  8, 16), BGR555( 6, 16, 24), CALM_TOP },
    { BGR555(1,  5, 10), BGR555(3, 10, 18), BGR555( 9, 19, 26), CALM_TOP },
    { BGR555(2,  5, 10), BGR555(4, 12, 20), BGR555(12, 23, 28), CALM_TOP },
    { BGR555(2,  6, 11), BGR555(5, 14, 22), BGR555(15, 27, 30), CALM_TOP }
};

void doom_tiles_calm(u16 *c, u8 age) BANKED {
    u8 i, k = (u8)(age >> 3) & 7;
    if (k >= CALM_LEVELS) k = (u8)(8 - k);
    for (i = 0; i < 4; ++i) c[i] = calm[k][i];
    if (!hexa_boss_active) wards(age);
}

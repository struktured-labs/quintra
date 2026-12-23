#pragma bank 17
// Cold bank 17: bank 40 dropped under the 256 B floor once main's
// will_levels.c joined it. Every entry point is BANKED and every helper
// static; palette_*_load and set_*_data are home-bank calls.
// Boss Rush build screen, gift select and results dressing (see rush_gift.h).
//
// Scratch VRAM, all reloaded by room_enter before anything else draws:
//   BG tiles 96..107 (dungeon tiles) hold the frame, rule and marks.
//   OBJ tiles 0..11 (class sprites) hold three 16x16 gift icons, pixel
//   doubled from the 8x8 item art in ROM. The results page uses
//   the class sprites as they are, for the hero portrait.
// BG palettes 1..7 and all OBJ palettes are page-local the same way: the
// next room, class select or the title loads its own.

#include "render/solmar_art.h"
#include <gb/gb.h>
#include <gb/cgb.h>
#include <gbdk/console.h>

#include "core/types.h"
#include "game/room.h"
#include "game/rush_gift.h"
#include "game/player.h"
#include "render/class_palettes.h"
#include "render/palette.h"
#include "render/text.h"
#include "render/tiles.h"

#define T_TL    96u
#define T_TR    97u
#define T_BL    98u
#define T_BR    99u
#define T_HT   100u
#define T_HB   101u
#define T_VL   102u
#define T_VR   103u
#define T_RULE 104u
#define T_GEM  105u
#define T_SKULL 106u
#define T_RING 107u
#define T_COUNT 12u

#define P_TEXT   0u
#define P_IDLE   1u
#define P_SEL    2u
#define P_GOLD   3u
#define P_FX     4u   // effect line, idle; P_FX + 1 when selected
#define P_RED    6u

#define NAVY BGR555(2, 1, 6)

static const u8 dress_tiles[T_COUNT][16] = {
    { 0x00,0x3F,0x3F,0x40,0x40,0x80,0x40,0x80,0x40,0x80,0x40,0x80,0x40,0x80,0x40,0x80 },
    { 0x00,0xFC,0xFC,0x02,0x02,0x01,0x02,0x01,0x02,0x01,0x02,0x01,0x02,0x01,0x02,0x01 },
    { 0x40,0x80,0x40,0x80,0x40,0x80,0x40,0x80,0x40,0x80,0x40,0x80,0x3F,0x40,0x00,0x3F },
    { 0x02,0x01,0x02,0x01,0x02,0x01,0x02,0x01,0x02,0x01,0x02,0x01,0xFC,0x02,0x00,0xFC },
    { 0x00,0xFF,0xFF,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00 },
    { 0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0xFF,0x00,0x00,0xFF },
    { 0x40,0x80,0x40,0x80,0x40,0x80,0x40,0x80,0x40,0x80,0x40,0x80,0x40,0x80,0x40,0x80 },
    { 0x02,0x01,0x02,0x01,0x02,0x01,0x02,0x01,0x02,0x01,0x02,0x01,0x02,0x01,0x02,0x01 },
    { 0x00,0x00,0x00,0x00,0x00,0x00,0x00,0xFF,0xFF,0x00,0x00,0x00,0x00,0x00,0x00,0x00 },
    { 0x18,0x18,0x34,0x3C,0x72,0x7E,0xE1,0xFF,0x81,0x7E,0x42,0x3C,0x24,0x18,0x18,0x00 },
    { 0x3C,0x3C,0x7E,0x7E,0x7E,0x5A,0x7E,0x7E,0x3C,0x24,0x3C,0x3C,0x2A,0x2A,0x00,0x00 },
    { 0x00,0x00,0x00,0x3C,0x00,0x42,0x00,0x42,0x00,0x42,0x00,0x42,0x00,0x3C,0x00,0x00 },
};

static const u16 dress_bg_pal[6][4] = {
    { NAVY, BGR555(5, 3, 10), BGR555(10, 7, 17), BGR555(19, 17, 25) },        // idle
    { BGR555(6, 3, 13), BGR555(17, 10, 2), BGR555(31, 24, 6), BGR555(31, 31, 31) }, // lit
    { NAVY, BGR555(14, 8, 2), BGR555(26, 18, 4), BGR555(31, 26, 10) },        // gold
    { NAVY, BGR555(5, 3, 10), BGR555(10, 7, 17), BGR555(12, 20, 16) },        // effect idle
    { BGR555(6, 3, 13), BGR555(17, 10, 2), BGR555(31, 24, 6), BGR555(14, 31, 20) }, // effect lit
    { NAVY, BGR555(12, 2, 4), BGR555(26, 6, 8), BGR555(31, 16, 16) },         // red
};

// Icon colours 1..3 per gift (colour 0 is clear): detail, dark, main.
// Order: ids 20..31, then 45..48.
static const u16 gift_pal[21][3] = {
    { BGR555(31, 22, 22), BGR555(12, 1, 3),  BGR555(30, 6, 8)   }, // iron heart
    { BGR555(26, 31, 31), BGR555(3, 8, 16),  BGR555(10, 22, 31) }, // speed ring
    { BGR555(31, 28, 14), BGR555(14, 4, 1),  BGR555(31, 14, 4)  }, // powerstone
    { BGR555(30, 26, 18), BGR555(10, 6, 2),  BGR555(22, 15, 8)  }, // tough skin
    { BGR555(31, 31, 20), BGR555(16, 9, 1),  BGR555(31, 24, 4)  }, // lucky coin
    { BGR555(26, 26, 31), BGR555(5, 3, 14),  BGR555(14, 12, 31) }, // mana gem
    { BGR555(22, 31, 28), BGR555(2, 9, 8),   BGR555(6, 24, 20)  }, // ward charm
    { BGR555(31, 31, 28), BGR555(12, 9, 5),  BGR555(29, 27, 20) }, // swift fang
    { BGR555(28, 31, 20), BGR555(3, 10, 2),  BGR555(10, 27, 8)  }, // hunters eye
    { BGR555(31, 18, 24), BGR555(9, 1, 5),   BGR555(25, 3, 12)  }, // vamp sigil
    { BGR555(30, 28, 31), BGR555(8, 5, 14),  BGR555(20, 14, 30) }, // rift flail
    { BGR555(30, 31, 31), BGR555(5, 9, 16),  BGR555(16, 26, 31) }, // astral spear
    { BGR555(31, 26, 14), BGR555(11, 6, 2),  BGR555(26, 16, 6)  }, // boomerang
    { BGR555(31, 31, 31), BGR555(7, 8, 11),  BGR555(20, 22, 25) }, // hookshot
    { BGR555(31, 30, 20), BGR555(10, 9, 4),  BGR555(26, 24, 12) }, // morningstar
    { BGR555(12, 12, 20), BGR555(4, 4, 8),   BGR555(31, 14, 6)  }, // bomb bag
    { BGR555(31, 22, 18), BGR555(10, 2, 2),  BGR555(30, 8, 6)   }, // rift bomb
    { BGR555(31, 31, 24), BGR555(8, 4, 14),  BGR555(22, 16, 31) }, // echo chime
    { BGR555(28, 31, 31), BGR555(4, 8, 14),  BGR555(14, 24, 30) }, // mirror shard
    { BGR555(31, 28, 16), BGR555(12, 4, 1),  BGR555(31, 16, 4)  }, // blast seed
    { BGR555(30, 26, 31), BGR555(8, 2, 14),  BGR555(24, 12, 31) }, // rift lens
};

static u8 *dress_map(void) {
    return (LCDC_REG & LCDCF_BG9C00) ? (u8 *)0x9C00 : (u8 *)0x9800;
}

static void put_tile(u8 x, u8 y, u8 tile) {
    VBK_REG = 0;
    set_tiles(x, y, 1, 1, dress_map(), &tile);
}

// One palette across w cells of row y (attribute map, VRAM bank 1).
static void paint(u8 x, u8 y, u8 w, u8 pal) {
    u8 row[20];
    u8 i;
    for (i = 0; i < w; ++i) row[i] = pal;
    VBK_REG = 1;
    set_tiles(x, y, w, 1, dress_map(), row);
    VBK_REG = 0;
}

static void hline(u8 x0, u8 x1, u8 y, u8 left, u8 mid, u8 right) {
    u8 row[20];
    u8 x, n = 0;
    row[n++] = left;
    for (x = (u8)(x0 + 1u); x < x1; ++x) row[n++] = mid;
    row[n++] = right;
    VBK_REG = 0;
    set_tiles(x0, y, n, 1, dress_map(), row);
}

static void box(u8 x0, u8 y0, u8 x1, u8 y1) {
    u8 y;
    hline(x0, x1, y0, T_TL, T_HT, T_TR);
    for (y = (u8)(y0 + 1u); y < y1; ++y) {
        put_tile(x0, y, T_VL);
        put_tile(x1, y, T_VR);
    }
    hline(x0, x1, y1, T_BL, T_HB, T_BR);
}

// Ruled title row: "--<>  TITLE  <>--" with the rule in `pal`.
static void title_rule(u8 y, u8 pal) {
    put_tile(0, y, T_RULE); put_tile(1, y, T_RULE); put_tile(2, y, T_GEM);
    put_tile(17, y, T_GEM); put_tile(18, y, T_RULE); put_tile(19, y, T_RULE);
    paint(0, y, 3, pal);
    paint(17, y, 3, pal);
}

// Frame tiles, `n` page palettes from slot 1, and every sprite parked.
static void dress_page(const u16 (*pal)[4], u8 n) {
    u8 i;
    VBK_REG = 0;
    set_bkg_data(T_TL, T_COUNT, dress_tiles[0]);
    for (i = 0; i < n; ++i) palette_bg_load((u8)(i + 1u), pal[i]);
    for (i = 0; i < 40; ++i) move_sprite(i, 0, 0);
    SPRITES_8x8;
}

static void dress_common(void) { dress_page(dress_bg_pal, 6); }

// ---- gift select ----------------------------------------------------------

static u8 gift_ix(u8 id) {
    if (id >= 20u && id <= 31u) return (u8)(id - 20u);
    if (id >= 45u && id <= 48u) return (u8)(id - 33u);
    if (id >= 40u && id <= 44u) return (u8)(id - 24u);
    return 0;
}

// 4 bits -> 8 bits, each pixel doubled.
static const u8 dbl[16] = {
    0x00, 0x03, 0x0C, 0x0F, 0x30, 0x33, 0x3C, 0x3F,
    0xC0, 0xC3, 0xCC, 0xCF, 0xF0, 0xF3, 0xFC, 0xFF,
};

// Doubles the gift's 8x8 icon (copied from ROM, bank 10) into OBJ tiles
// dst..dst+3: TL, TR, BL, BR.
static void build_icon(u8 id, u8 dst) {
    u8 src[16];
    u8 out[16];
    u8 q, r, lo, hi, a, b;
    const u8 *row;
    tiles_copy_gift_icon(id, src);
    for (q = 0; q < 4; ++q) {
        row = src + ((q & 2u) ? 8u : 0u);
        for (r = 0; r < 4; ++r) {
            lo = row[0];
            hi = row[1];
            row += 2;
            if (q & 1u) { lo &= 15u; hi &= 15u; }
            else { lo = (u8)(lo >> 4); hi = (u8)(hi >> 4); }
            a = dbl[lo];
            b = dbl[hi];
            out[r * 4u] = a; out[r * 4u + 2u] = a;
            out[r * 4u + 1u] = b; out[r * 4u + 3u] = b;
        }
        set_sprite_data((u8)(dst + q), 1, out);
    }
}

static u16 dim(u16 c) {
    return (u16)(((c >> 1) & 0x3DEFu) + ((c >> 2) & 0x1CE7u));
}

// OBJ palette `slot` = gift colours, dimmed for an unlit card.
static void gift_palette(u8 slot, u8 id, u8 lit) {
    u16 p[4];
    const u16 *g = gift_pal[gift_ix(id)];
    u8 i;
    p[0] = 0;
    for (i = 0; i < 3; ++i) p[i + 1u] = lit ? g[i] : dim(g[i]);
    palette_obj_load(slot, p);
}

void rush_gift_select(u8 cursor) BANKED {
    u8 i, j, top, lit, pal;
    for (i = 0; i < 3; ++i) {
        top = RUSH_CARD_TOP(i);
        lit = (u8)(i == cursor);
        pal = lit ? P_SEL : P_IDLE;
        paint(1, top, 18, pal);
        paint(1, (u8)(top + 1u), 18, pal);
        paint(1, (u8)(top + 2u), 18, (u8)(P_FX + lit));
        paint(1, (u8)(top + 3u), 18, pal);
        for (j = 0; j < 4; ++j)
            set_sprite_prop((u8)(i * 4u + j), lit ? i : (u8)(i + 3u));
    }
}

void rush_gift_dress_cards(const u8 *offer, u8 cursor) BANKED {
    u8 i, j, top;
    dress_common();
    title_rule(0, P_GOLD);
    paint(1, 1, 12, P_IDLE);          // boss just beaten
    paint(14, 1, 6, P_GOLD);          // its time
    put_tile(1, 2, T_GEM);
    put_tile(17, 2, T_GEM);
    paint(0, 2, 20, P_GOLD);          // CHOOSE A GIFT
    paint(1, 17, 4, P_GOLD);          // NEXT
    for (i = 0; i < 3; ++i) {
        top = RUSH_CARD_TOP(i);
        box(1, top, 18, (u8)(top + 3u));
        build_icon(offer[i], (u8)(i * 4u));
        gift_palette(i, offer[i], 1);
        gift_palette((u8)(i + 3u), offer[i], 0);
        for (j = 0; j < 4; ++j) {
            u8 s = (u8)(i * 4u + j);
            set_sprite_tile(s, s);
            move_sprite(s, (u8)(32u + ((j & 1u) ? 8u : 0u)),
                (u8)((top + 1u) * 8u + 16u + ((j & 2u) ? 8u : 0u)));
        }
    }
    rush_gift_select(cursor);
}

// ---- build screen (#1708) -------------------------------------------------

// Each panel has its own tint, so colour 0 is the panel's floor, 1 and 2 the
// frame's inner and outer line, 3 the text.
#define PR_HERO  1u
#define PR_STATS 2u
#define PR_KIT   3u
#define PR_FOE   4u
#define PR_GOLD  5u   // title rule and button names, on the page's navy
#define PR_SLOT  6u   // A / B / + marks and the kit label, on the kit's tint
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

// Fixed text in capitals, digits and spaces, written as one row of tiles.
// The console prints a character at a time, and this page's labels alone
// took it over a frame; the page must be up before an early A press.
static void label(u8 x, u8 y, const char *text) {
    u8 row[20];
    u8 n = 0;
    char c;
    while ((c = text[n]) != 0) {
        // font_min, loaded at tile 0: space, 0-9, A-Z.
        row[n++] = c == ' ' ? 0u
            : (u8)(c < 'A' ? c - '0' + 1 : c - 'A' + 11);
    }
    VBK_REG = 0;
    set_tiles(x, y, n, 1, dress_map(), row);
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
    set_tiles(x, y, 2, 1, dress_map(), row);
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
    else gift_palette(pal, id, 1);
    set_sprite_tile(oam, tile);
    set_sprite_prop(oam, pal);
    move_sprite(oam, ox, (u8)(y * 8u + 16u));
}

void rush_gift_reveal_mode(u8 first) BANKED {
    label(5, 0, first ? " PRACTICE " : "BOSS  RUSH");
    label(RUSH_REVEAL_FOE_X, RUSH_REVEAL_FOE_Y, "            ");
    label(RUSH_REVEAL_FOE_X, (u8)(RUSH_REVEAL_FOE_Y + 1u),
        first ? "   OF 10   GIFTS" : "                ");
    label(1, 16, first ? "A FIGHT  B RESET  " : "A FIGHT  10 BOSSES");
    if (first) {
        number(RUSH_REVEAL_FOE_X, (u8)(RUSH_REVEAL_FOE_Y + 1u), (u8)(first + 1u));
        number((u8)(RUSH_REVEAL_FOE_X + 8u), (u8)(RUSH_REVEAL_FOE_Y + 1u), first);
    }
}

void rush_gift_dress_reveal(const u8 *kit) BANKED {
    // OBJ palette 1 is the portrait's.
    static const u8 kit_pal[RUSH_KIT_ROWS] = { 0, 2, 3, 4 };
    static const u8 stat_icon[3] = { 20, 22, 23 };   // heart, power, skin
    u8 i, y, tile;
    u8 base = (u8)(SPR_CLASS_BASE + (u8)((player.class_id < 5u ? player.class_id : 0u)
        * SPR_CLASS_STRIDE));
    dress_page(reveal_bg_pal, 7);
    title_rule(0, PR_GOLD);
    paint(3, 0, 14, PR_GOLD);

    panel(0, 1, 9, 5, PR_HERO, "VESSEL");
    paint(1, RUSH_REVEAL_NAME_Y, 8, PR_NAME);
    panel(10, 1, 19, 5, PR_STATS, "STATS");
    label(12, 2, "HP");
    number(14, 2, player.hp);
    gotoxy(16, 2); text_write("/");
    number(17, 2, player.hp_max);
    label(12, 3, "ATK");
    number(17, 3, player.atk);
    label(12, 4, "DEF");
    number(17, 4, player.def);

    panel(0, 6, 19, 11, PR_KIT, "STARTING KIT");
    paint(2, 6, 12, PR_SLOT);
    panel(0, 12, 19, 15, PR_FOE, "FIRST FOE");
    label(2, 15, "LEFT RIGHT  BOSS");
    put_tile(1, RUSH_REVEAL_FOE_Y, T_SKULL);
    put_tile(1, (u8)(RUSH_REVEAL_FOE_Y + 1u), T_GEM);
    paint(0, 16, 20, P_TEXT);
    paint(0, 17, 20, P_TEXT);
    paint(1, 16, 1, PR_GOLD);
    paint(1, 17, 6, PR_GOLD);
    label(1, 17, "SELECT  PICK HERO");

    // The page follows the title or class select, and both leave the class
    // atlas loaded. Solmar alone has no slot in it. The small
    // icons take the seven tiles after the portrait's: class select and
    // room_enter reload the atlas.
    if (PLAYER_IS_SOLMAR) solmar_preview_load(base);
    // A kit's relics can start the run at the marked tier. A re-picked hero
    // of the same tier comes from class select in plain art.
    if (room_appearance_tier >= 2) gear_art_load(room_appearance_tier, 1);
    class_palette_load_hero(player.class_id, room_appearance_tier, 0);
    for (i = 0; i < 4; ++i) {
        set_sprite_tile(i, (u8)(base + i));
        set_sprite_prop(i, 1);
        move_sprite(i, (u8)(40u + ((i & 1u) ? 8u : 0u)),
            (u8)(32u + ((i & 2u) ? 8u : 0u)));
    }
    tile = (u8)(base + 4u);
    for (i = 0; i < 7u; ++i) {
        if (tile >= 20u) tile = 0;
        if (i < RUSH_KIT_ROWS) {
            if (kit[i] != RUSH_KIT_NONE) {
                y = (u8)(RUSH_REVEAL_KIT_Y + i);
                paint(1, y, 1, PR_SLOT);
                if (i < 2u) label(1, y, i ? "B" : "A");
                else { gotoxy(1, y); text_write("+"); }
                small_icon((u8)(4u + i), tile, kit_pal[i], kit[i], 32, y);
            }
        } else {
            y = (u8)(i - RUSH_KIT_ROWS);
            // Three pixels short of its column, clear of the label.
            small_icon((u8)(4u + i), tile, (u8)(1u + i), stat_icon[y], 93,
                (u8)(2u + y));
        }
        ++tile;
    }
}

// ---- results ---------------------------------------------------------------

void rush_gift_dress_results(u8 beaten, u8 failed, u8 first) BANKED {
    u8 k, y, edge = failed ? P_RED : P_GOLD;
    u8 base = (u8)(SPR_CLASS_BASE + (u8)((player.class_id < 5u ? player.class_id : 0u)
        * SPR_CLASS_STRIDE));
    dress_common();
    title_rule(0, edge);
    box(0, 1, 19, 12);
    paint(0, 1, 20, edge);
    paint(0, 12, 20, edge);
    for (k = 0; k < 10u; ++k) {
        y = (u8)(2u + k);
        paint(0, y, 1, edge);
        paint(19, y, 1, edge);
        if (k >= first && k < beaten) {
            put_tile(1, y, T_GEM);
            paint(1, y, 1, P_GOLD);
            paint(14, y, 5, P_GOLD);
        } else if (k == beaten && failed) {
            put_tile(1, y, T_SKULL);
            paint(1, y, 18, P_RED);
        } else {
            put_tile(1, y, T_RING);
            paint(1, y, 18, P_IDLE);
        }
    }
    paint(1, 13, 4, P_GOLD);          // TIME
    paint(1, 14, 5, P_GOLD);          // SCORE
    paint(1, 16, 13, P_IDLE);         // SEED
    paint(1, 17, 5, P_GOLD);          // START
    // The hero's portrait beside the totals, greyed down for a fall.
    tiles_load_all_class_sprites();
    solmar_art_load();
    if (room_appearance_tier >= 2) gear_art_load(room_appearance_tier, 1);
    class_palette_load_hero(player.class_id, room_appearance_tier, 0);
    if (failed) {
        u16 p[4];
        for (k = 0; k < 4; ++k) p[k] = dim(dim(obj_pal_cache[1][k]));
        palette_obj_load(1, p);
    }
    for (k = 0; k < 4; ++k) {
        set_sprite_tile(k, (u8)(base + k));
        set_sprite_prop(k, 1);
        move_sprite(k, (u8)(136u + ((k & 1u) ? 8u : 0u)),
            (u8)(120u + ((k & 2u) ? 8u : 0u)));
    }
}

void rush_gift_hide(void) BANKED {
    u8 i;
    for (i = 0; i < 12; ++i) move_sprite(i, 0, 0);
}

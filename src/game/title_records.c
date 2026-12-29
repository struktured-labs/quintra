#pragma bank 59   /* moved from bank 3 when it got its frames (#1824) */
// SELECT on the title: the player's records, and with RIGHT the best Boss
// Rush. The frames, colours and tile text are the Boss Rush build screen's
// (page_panel.h). Both pages use the same seven panel colours, and every line
// is written whole, so turning from one to the other never blanks the screen.
//
//   RECORDS                         BOSS RUSH
//   0      ruled title              0      ruled title
//   1..6   CROWNS: five heroes      1..10  BEST RUN: how far, who stopped it
//   7..10  best score, fastest win  11..14 rushes and clears
//   11..15 CAMPAIGN
//   16..17 controls                 16..17 controls
//
// Nothing here writes SRAM.
#include <gb/gb.h>
#include <gb/cgb.h>
#include <gbdk/console.h>

#include "audio/sfx.h"
#include "core/types.h"
#include "game/boss_rush.h"
#include "game/class_select.h"
#include "game/lore_text.h"
#include "game/sram.h"
#include "game/title.h"
#include "render/crown_tiles.h"
#include "render/lcd_veil.h"
#include "render/page_panel.h"
#include "game/duel.h"
#include "render/page_words.h"
#include "render/palette.h"
#include "render/tiles.h"
#include "render/title_page.h"

#define BANK1    0x08u
#define MIRROR   0x20u
#define T_TALL   0u          // BG bank 1: ten digits and a colon, two tiles each
#define T_COLON  106u        // over the frame set's skull, bank 0
#define T_FACE   40u         // OBJ 40..51: clear of the title's heroes
#define COLON    10u         // in a run of digits
#define HEROES   5u

static const u16 text_pal[4] = {
    PAGE_NAVY, BGR555(8, 4, 16), BGR555(28, 22, 6), BGR555(31, 31, 31)
};

// ---- numbers ---------------------------------------------------------------

// v as digits 0..9, most significant first; how many.
static u8 digits(u16 v, u8 *out) {
    static const u16 unit[5] = { 10000u, 1000u, 100u, 10u, 1u };
    u8 i, d, n = 0;
    for (i = 0; i < 5u; ++i) {
        for (d = 0; v >= unit[i]; ++d) v -= unit[i];
        if (d || n || i == 4u) out[n++] = d;
    }
    return n;
}

// Seconds as M:SS; how many.
static u8 clock(u16 t, u8 *out) {
    u8 n = digits((u16)(t / 60u), out), s = (u8)(t % 60u);
    out[n++] = COLON;
    out[n++] = (u8)(s / 10u);
    out[n++] = (u8)(s % 10u);
    return n;
}

// One line inside a panel, columns 1..18: a label at the left, digits flush
// right.
static void line(u8 y, const char *label, const u8 *num, u8 n) {
    u8 row[18];
    u8 i = 0, d;
    for (; *label; ++i, ++label) row[i] = PAGE_FONT((u8)*label);
    for (; i < 18u; ++i) row[i] = 0;
    while (n) {
        d = num[--n];
        row[--i] = d == COLON ? T_COLON : (u8)(d + 1u);
    }
    page_tiles(1, y, 18, row);
}

static void count(u8 y, const char *label, u16 v) {
    u8 num[5];
    u8 n = digits(v, num);
    line(y, label, num, n);
}

// Digits two cells high, right-aligned on cell x of rows y and y + 1, on a
// line of eight cells.
static void tall(u8 x, u8 y, const u8 *num, u8 n) {
    u8 row[8];
    u8 half, i, k;
    x -= 7u;
    for (half = 0; half < 2u; ++half, ++y) {
        for (i = 0; i < 8u; ++i) {
            k = (u8)(8u - n);
            row[i] = i < k ? (u8)(T_TALL + 22u) : (u8)(T_TALL + (num[(u8)(i - k)] << 1) + half);
        }
        page_tiles(x, y, 8, row);
        page_paint(x, y, 8, PAGE_PAL_BROWN_GOLD | BANK1);
    }
}

// The tall digits, out of the font already in VRAM, each line of it twice.
static void load_digits(void) {
    static const u8 dots[8] = { 0, 0, 0x18, 0x18, 0, 0x18, 0x18, 0 };
    u8 src[16], out[32];
    u8 d, i;
    for (d = 0; d < 12u; ++d) {
        if (d < 10u) get_bkg_data((u8)(d + 1u), 1, src);
        else for (i = 0; i < 16u; ++i) src[i] = d == 10u ? dots[i >> 1] : 0u;
        if (d == 10u) set_bkg_data(T_COLON, 1, src);
        for (i = 0; i < 8u; ++i) {
            u8 at = (u8)(i << 2);
            out[at] = out[at + 2u] = src[(u8)(i << 1)];
            out[at + 1u] = out[at + 3u] = src[(u8)((u8)(i << 1) + 1u)];
        }
        VBK_REG = 1;
        set_bkg_data((u8)(T_TALL + (d << 1)), 2, out);
        VBK_REG = 0;
    }
}

// ---- the page --------------------------------------------------------------

// The part both pages share. From the title (`fresh`) it goes black first and
// loads the colours; a page turn keeps them.
static void open(u8 fresh, const char *title) {
    if (fresh) {
        palette_obj_pending_commit = 0;
        title_page_leave();
        palette_bg_load(0, text_pal);
        page_palettes();
    }
    page_frame(PAGE_PAL_GOLD);           // the ruled title; parks every sprite
    page_paint(0, 0, 20, PAGE_PAL_GOLD);
    if (fresh) load_digits();            // page_frame brought its own tile 106
    else {
        static const u8 dots[16] = { 0,0, 0,0, 0x18,0x18, 0x18,0x18, 0,0, 0x18,0x18, 0x18,0x18, 0,0 };
        set_bkg_data(T_COLON, 1, dots);
    }
    page_centred(4, 0, title);
}

// A word set into a panel's edge, over the frame.
static void edge(u8 x, u8 y, const char *text, u8 pal) {
    u8 row[18];
    u8 n = 0;
    while (text[n]) { row[n] = PAGE_FONT((u8)text[n]); ++n; }
    page_tiles(x, y, n, row);
    page_paint(x, y, n, pal);
}

static void footer(u8 y, const char *text) {
    page_centred(0, y, text);
    page_paint(0, y, 20, 0);
}

static void close_up(u8 fresh) {
    if (fresh) lcd_veil_down_sprites();
}

// Pages 2 and 3, the help: the title row and the footer's colours. title.c
// writes the words.
void title_help_dress(u8 page) BANKED {
    u8 y;
    open(0, page == 2u ? "CONTROLS" : "JOURNEY");
    for (y = 1; y < 18u; ++y) footer(y, "");
    page_paint(2, 17, 1, PAGE_PAL_GOLD);
    page_paint(page == 2u ? 11u : 12u, 17, 1, PAGE_PAL_GOLD);
}

// ---- Records ---------------------------------------------------------------

#define HALF(c) ((u16)(((c) >> 1) & 0x3DEFu))

// Hero h's portrait, four sprites from OAM `oam`, its corner on pixel (x, y).
static void hero(u8 oam, u8 h, u8 pal, u8 x, u8 y) {
    u8 i;
    for (i = 0; i < 4u; ++i, ++oam) {
        set_sprite_tile(oam, (u8)(SPR_CLASS_BASE + (u8)(h << 2) + i));
        set_sprite_prop(oam, pal);
        move_sprite(oam, (u8)(x + 8u + ((i & 1u) << 3)), (u8)(y + 16u + ((i & 2u) << 2)));
    }
}

// The five heroes, each with the crown it has won; the others in the dark.
static void crowns(void) {
    u8 row[18];
    u8 h, i, x, wins, normal;
    class_select_load_crowns();          // tiles, and wins and tiers from SRAM
    class_select_arm_crown_pals();
    palette_obj_load(6, obj_pal_cache[CS_PAL_OBJ_GOLD]);
    palette_obj_load(7, obj_pal_cache[CS_PAL_OBJ_ROYAL]);
    palette_obj_cache_title();
    for (i = 0; i < 18u; ++i) row[i] = 0;
    for (h = 2; h < 5u; ++h) page_tiles(1, h, 18, row);
    for (h = 0; h < HEROES; ++h) {
        x = (u8)(h << 2);                // cells 1, 5, 9, 13, 17, two wide
        wins = class_select_hero_wins[h];
        if (!wins) for (i = 0; i < 4u; ++i) {
            u16 c = obj_pal_cache[(u8)(h + 1u)][i];
            obj_pal_cache[(u8)(h + 1u)][i] = HALF(HALF(c));
        }
        palette_obj_load((u8)(h + 1u), obj_pal_cache[(u8)(h + 1u)]);
        hero((u8)(h << 2), h, (u8)(h + 1u), (u8)((u8)(x + 1u) << 3), 24);
        if (wins) {
            normal = class_select_hero_tier[h] >= CROWN_TIER_NORMAL;
            set_sprite_tile((u8)(20u + h), normal ? SPR_CROWN_NORMAL : SPR_CROWN_EASY);
            set_sprite_prop((u8)(20u + h), normal ? 7u : 6u);
            move_sprite((u8)(20u + h), (u8)((u8)(x << 3) + 20u), 32);   // clear of the hero's ten on a line
            // Two cells under each hero, 99 at most: five of three digits do
            // not fit. Choose Your Vessel has the exact count.
            if (wins > 99u) wins = 99;
            if (wins > 9u) row[x] = (u8)(wins / 10u + 1u);
            row[(u8)(x + 1u)] = (u8)(wins % 10u + 1u);
        }
    }
    page_tiles(1, 5, 18, row);
    page_paint(1, 5, 18, PAGE_PAL_PURPLE_GOLD);
}

void title_records_render(u8 fresh) BANKED {
    u8 num[8];
    u8 i, n;
    u16 runs = sram_meta_runs(), wins = sram_meta_wins(), t = sram_meta_best_time();
    open(fresh, "RECORDS");

    page_panel(0, 1, 19, 6, PAGE_PAL_PURPLE);
    edge(2, 1, "CROWNS", PAGE_PAL_PURPLE_GOLD);
    crowns();
    duel_record_line();

    page_panel(0, 7, 9, 10, PAGE_PAL_BROWN);
    edge(1, 7, "HI SCORE", PAGE_PAL_BROWN_GOLD);
    n = digits(sram_meta_best(), num);
    tall(8, 8, num, n);
    page_panel(10, 7, 19, 10, PAGE_PAL_BROWN);
    edge(11, 7, "FAST WIN", PAGE_PAL_BROWN_GOLD);
    if (t != 0xFFFFu) {
        n = clock(t, num);
        tall(18, 8, num, n);
    } else {
        tall(18, 8, num, 0);
        edge(11, 8, "NONE YET", PAGE_PAL_BROWN);
        // Its lower line is blank: tile 0 of bank 0.
        for (i = 0; i < 8u; ++i) num[i] = 0;
        page_tiles(11, 9, 8, num);
        page_paint(11, 9, 8, PAGE_PAL_BROWN);
    }

    page_panel(0, 11, 19, 15, PAGE_PAL_TEAL);
    edge(2, 11, "CAMPAIGN", PAGE_PAL_TEAL);
    count(12, "RUNS", runs);
    count(13, "WINS", wins);
    count(14, "FALLEN", (u16)(runs - wins));
    // Earned once with all nine Farfold relics (#256): until then the page
    // does not say there is anything to earn.
    if (sram_meta_flags() & META_FLAG_FARFOLD_CROWN)
        edge(3, 15, "FARFOLD CROWN", PAGE_PAL_GOLD);
    else edge(1, 15, "KNOWLEDGE PERSISTS", PAGE_PAL_TEAL);

    footer(16, "START  WATCH INTRO");
    page_paint(1, 16, 5, PAGE_PAL_GOLD);
    footer(17, "A HELP B BACK  RUSH ");
    page_paint(0, 17, 1, PAGE_PAL_GOLD);
    page_paint(7, 17, 1, PAGE_PAL_GOLD);
    n = PAGE_T_ARROW;
    page_tiles(19, 17, 1, &n);
    page_paint(19, 17, 1, PAGE_PAL_GOLD);
    close_up(fresh);
}

// ---- Boss Rush's -----------------------------------------------------------

static const char * const hero_name[6] = {
    "WOLFKIN", "SAURAN", "CORVIN", "PICSEAN", "VESPINE", "SOLMAR",
};

// `left` at the left of a panel's line, `right` flush right.
static void pair(u8 y, const char *left, const char *right) {
    u8 row[18];
    u8 i = 0, n = 0;
    for (; *left; ++i, ++left) row[i] = PAGE_FONT((u8)*left);
    for (; i < 18u; ++i) row[i] = 0;
    while (right[n]) ++n;
    while (n) {
        u8 c = (u8)right[--n];           // PAGE_FONT names its argument thrice
        row[--i] = PAGE_FONT(c);
    }
    page_tiles(1, y, 18, row);
}

void rush_records_render(void) BANKED {
    rush_rec_t rec;
    char seed[9];
    u8 num[8], blank[18];
    u8 i, n, tag;
    rush_rec_load(&rec);
    // Records' tall digits are bank 1 tiles: blank them with their bank bit,
    // or the panel below shows them as letters for a moment.
    for (i = 0; i < 18u; ++i) blank[i] = 0;
    for (i = 8; i < 10u; ++i) {
        page_paint(1, i, 18, PAGE_PAL_RED);
        page_tiles(1, i, 18, blank);
    }
    open(0, "BOSS RUSH");
    page_panel(0, 1, 19, 10, PAGE_PAL_RED);
    edge(2, 1, "BEST RUN", PAGE_PAL_RED);
    tag = rec.best_tag;
    for (i = 2; i < 10u; ++i) pair(i, "", "");
    if (!rec.tries) {
        pair(5, "    NO RUSH YET", "");
        pair(7, "  TEN BOSSES WAIT", "");
    } else {
        // Who stopped it, with his face; cleared, or Hexa: a crown.
        if (rec.best_k >= RUSH_BOSSES) {
            pair(2, "", "CLEARED     ");
            if (rec.best_k > RUSH_BOSSES) pair(3, "", "SOLMAR TOO  ");   // #1915
        }
        else {
            pair(2, "", "  OF 10     ");
            n = digits(rec.best_k, num);
            num[0]++;
            page_tiles(7, 2, 1, num);
            pair(3, "", "FELL TO     ");
            if (rec.best_k < 9u) {
                gotoxy(7, 4);
                boss_card_draw(rec.best_k, 0);
            } else pair(4, "", "HEXA DRAGMAR");
        }
        if (rec.best_k < 9u) {
            for (i = 2; i < 5u; ++i) page_paint(2, i, 4, 0);
            rift_portrait(rec.best_k, 0, T_FACE, 2, 2, 6);
        } else {
            // Hexa has no portrait: the hero who stood before her, crowned if
            // she fell. Solmar is not in the title's atlas: the crown alone.
            class_select_load_crowns();
            class_select_arm_crown_pals();
            palette_obj_load(7, obj_pal_cache[CS_PAL_OBJ_ROYAL]);
            palette_obj_cache_title();
            n = tag & 7u;
            if (n < HEROES) {
                palette_obj_load(6, obj_pal_cache[(u8)(n + 1u)]);
                hero(0, n, 6, 24, 28);
            }
            if (rec.best_k >= RUSH_BOSSES) {
                set_sprite_tile(4, SPR_CROWN_NORMAL);
                set_sprite_prop(4, 7);
                move_sprite(4, 36, 36);
            }
        }
        n = clock(rec.best_time, num);
        line(6, "TIME", num, n);
        i = tag & 7u;
        if (i > RUSH_HERO_SOLMAR) i = 0;
        if (tag & RUSH_TAG_ECHO) {       // "CORVIN ECHO": line 8 is full
            pair(7, "HERO", "ECHO");
            for (n = 0; hero_name[i][n]; ++n) {}
            edge((u8)(14u - n), 7, hero_name[i], PAGE_PAL_RED);
        } else pair(7, "HERO", hero_name[i]);
        pair(8, "", "");
        if (tag & RUSH_TAG_PICKED) edge(1, 8, "PICKED", PAGE_PAL_RED);
        if (tag & RUSH_TAG_EASY) edge(8, 8, "EASY", PAGE_PAL_RED);
        if (tag & RUSH_TAG_REROLL) edge(13, 8, "REROLL", PAGE_PAL_RED);
        for (i = 0; i < 8u; ++i) {
            n = (u8)(rec.best_seed >> 28);
            seed[i] = (char)(n < 10u ? '0' + n : 'A' + n - 10u);
            rec.best_seed <<= 4;
        }
        seed[8] = 0;
        pair(9, "SEED", seed);
    }
    page_panel(0, 11, 19, 14, PAGE_PAL_TEAL);
    count(12, "RUSHES", rec.tries);
    count(13, "CLEARS", rec.clears);
    footer(15, "");
    footer(16, "A START A RUSH");
    page_paint(3, 16, 1, PAGE_PAL_GOLD);
    footer(17, "  RECORDS    B BACK ");
    n = PAGE_T_ARROW;
    page_tiles(0, 17, 1, &n);
    page_paint(0, 17, 1, PAGE_PAL_GOLD | MIRROR);
    page_paint(13, 17, 1, PAGE_PAL_GOLD);
}

#pragma bank 60   // pinned: banks 1-31 are full (CLAUDE.md)
// CHOOSE YOUR VESSEL's changing cells (#1748): the hero list, the mode, the
// stats and the kit text. class_select_dress.c has the page's layout and the
// frames and colours that never change while it is up.
#include <gb/gb.h>

#include "core/types.h"
#include "content.h"
#include "game/class_select.h"
#include "game/solmar.h"
#include "render/page_panel.h"

BANKREF(class_select_page_draw)

// A line on the kit panel's edge, the rest of the edge redrawn round it.
static void edge_line(u8 y, u8 edge, const char *text) {
    u8 row[18];
    u8 i, n = 0, x;
    while (text[n]) ++n;
    x = edge == PAGE_T_HB ? (u8)((18u - n) >> 1) : 1u;
    for (i = 0; i < 18u; ++i) row[i] = edge;
    for (i = 0; i < n; ++i, ++x) row[x] = PAGE_FONT((u8)text[i]);
    page_tiles(1, y, 18, row);
    // The edge keeps the frame's colours, which both kit palettes share.
    page_paint(1, y, 18, CS_PAL_KIT_GOLD);
}

// A fixed string of this bank's, through RAM: page_panel.c is in another.
static void word(u8 x, u8 y, const char *s) {
    char buf[21];
    u8 n = 0;
    while (s[n]) { buf[n] = s[n]; ++n; }
    buf[n] = 0;
    page_label(x, y, buf);
}

void class_select_page_draw(void) BANKED {
    char text[CS_KIT_W + 1u];
    u8 i, y;
    u8 sol = class_select_cursor == SOLMAR_CURSOR;
    const base_stats_t *b = &classes[sol ? 0 : class_select_cursor].base_stats;
    for (i = solmar_visible ? 0u : 1u; i <= N_CLASSES; ++i)
        class_select_list_row(i ? (u8)(i - 1u) : SOLMAR_CURSOR);
    word(6, 9, class_select_easy_mode ? "EASY  " : "NORMAL");
    page_paint(6, 9, 6, class_select_easy_mode ? CS_PAL_GOLD : CS_PAL_LAVENDER);

    page_number(17, CS_STAT_Y, sol ? SOLMAR_HP : b->hp_max);
    page_number(17, CS_STAT_Y + 1u, sol ? SOLMAR_MP : b->mp_max);
    page_number(17, CS_STAT_Y + 2u, sol ? SOLMAR_ATK : b->atk);
    page_number(17, CS_STAT_Y + 3u, sol ? SOLMAR_DEF : b->def);
    page_number(17, CS_STAT_Y + 4u, sol ? SOLMAR_SPD : b->spd);

    class_select_lore(0, text);
    edge_line(10, PAGE_T_HT, text);
    if (class_select_easy_mode) edge_line(CS_VOW_Y, PAGE_T_HB, "MORE HP  FEWER HEX");
    else {
        class_select_lore(1, text);
        edge_line(CS_VOW_Y, PAGE_T_HB, text);
    }
    for (i = 0; i < CS_KIT_ROWS; ++i) {
        y = (u8)(CS_KIT_Y + i);
        class_select_row_text(i, text);
        page_label(1, y, text);
        // Solmar's kit pick: the row being chosen is lit.
        if (i == 1u || i == 2u) {
            u8 mark = PAGE_T_ARROW;
            u8 lit = sol && solmar_focus == i;
            page_paint(2, y, 17, lit ? CS_PAL_KIT_GOLD : CS_PAL_KIT);
            if (lit) page_tiles(2, y, 1, &mark);
        }
    }
    word(0, 17, sol && solmar_focus ? " LR HERO    A NEXT  "
                                    : " A CHOOSE   B BACK  ");
}

#pragma bank 72   /* pinned: title_records.c's bank has no room */
// The duel's line on the Records page (#1915), on the crowns' lower edge.
// Nothing is said of it until it is won.
#include <gb/gb.h>

#include "core/types.h"
#include "game/class_select.h"
#include "game/duel.h"
#include "game/sram.h"
#include "render/page_panel.h"

#define LINE_X 3u
#define LINE_Y 6u

void duel_record_line(void) BANKED {
    static const char name[4] = { 'D', 'U', 'E', 'L' };
    u8 row[11], n = 5, i;
    u16 t;
    if (!sram_meta_duel(&t)) return;
    for (i = 0; i < 4u; ++i) row[i] = PAGE_FONT((u8)name[i]);
    row[4] = 0;
    // This font has no colon: 2M13S. Its digits begin at tile 1.
    i = t > 5999u ? 99u : (u8)(t / 60u);
    t = t > 5999u ? 59u : t % 60u;
    if (i > 9u) row[n++] = (u8)(i / 10u + 1u);
    row[n++] = (u8)(i % 10u + 1u);
    row[n++] = PAGE_FONT('M');
    row[n++] = (u8)((u8)t / 10u + 1u);
    row[n++] = (u8)((u8)t % 10u + 1u);
    row[n++] = PAGE_FONT('S');
    page_tiles(LINE_X + 1u, LINE_Y, n, row);
    page_paint(LINE_X + 1u, LINE_Y, n, PAGE_PAL_PURPLE_GOLD);
    twin_spark_put(LINE_X, LINE_Y, PAGE_PAL_PURPLE_GOLD);
}

void duel_page_line(void) BANKED {
    static const char line[] = "   EQUAL HEARTS   ";
    char buf[sizeof line];
    u8 i;
    if (!duel_pending) return;
    for (i = 0; i < sizeof line; ++i) buf[i] = line[i];      // page_panel.c is in another bank
    page_label(1, 0, buf);
}

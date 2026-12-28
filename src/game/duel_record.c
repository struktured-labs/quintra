#pragma bank 72   /* pinned: title_records.c's bank has no room */
// The duel's line on the Records page (#1915), on the crowns' lower edge.
// Nothing is said of it until it is won.
#include <gb/gb.h>

#include "core/types.h"
#include "game/class_select.h"
#include "game/duel.h"
#include "game/attract.h"
#include "game/sram.h"
#include "render/page_panel.h"

// The Solmar duel (#1915), its own block behind his crown: a missing or bad one
// reads as never beaten.
// [28] 'D' | [29] ver 1 | [30] tier | [31..32] best seconds, Normal |
// [33..34] Easy | [35] sum([28..34]).
#define DUEL_OFF     28
#define DUEL_SUM_OFF 35
#define SRAM_BASE     ((volatile u8 *)0xA000)

// As sram_meta.c's own pair, whose bank has no room for this.
static void meta_open(void) {
    disable_interrupts();
    ENABLE_RAM_MBC5;
    SWITCH_RAM_MBC5(1);
}

static void meta_close(void) {
    DISABLE_RAM_MBC5;
    enable_interrupts();
}

static u8 duel_sum(void) {
    u8 s = 0, i;
    for (i = DUEL_OFF; i < DUEL_SUM_OFF; ++i) s = (u8)(s + SRAM_BASE[i]);
    return s;
}

static u16 get16(u8 at) {
    return (u16)(SRAM_BASE[at] | ((u16)SRAM_BASE[(u8)(at + 1)] << 8));
}

static u8 duel_valid(void) {
    return SRAM_BASE[DUEL_OFF] == 'D' && SRAM_BASE[DUEL_OFF + 1] == 1
        && SRAM_BASE[DUEL_SUM_OFF] == duel_sum();
}

u8 sram_meta_duel(u16 *best) BANKED {
    u8 tier = 0;
    u16 t = 0xFFFF;
    meta_open();
    if (duel_valid()) {
        tier = SRAM_BASE[DUEL_OFF + 2];
        t = get16(tier >= CROWN_TIER_NORMAL ? DUEL_OFF + 3 : DUEL_OFF + 5);
    }
    meta_close();
    if (best) *best = t;
    return tier;
}

void sram_meta_note_duel(u8 easy, u16 seconds) BANKED {
    u8 at = easy ? DUEL_OFF + 5 : DUEL_OFF + 3, i;
    if (attract_demo) return;
    meta_open();
    if (!duel_valid()) {
        SRAM_BASE[DUEL_OFF] = 'D';
        SRAM_BASE[DUEL_OFF + 1] = 1;
        SRAM_BASE[DUEL_OFF + 2] = 0;
        for (i = 3; i < 7; ++i) SRAM_BASE[DUEL_OFF + i] = 0xFF;
    }
    i = easy ? CROWN_TIER_EASY : CROWN_TIER_NORMAL;
    if (SRAM_BASE[DUEL_OFF + 2] < i) SRAM_BASE[DUEL_OFF + 2] = i;
    if (seconds < get16(at)) {
        SRAM_BASE[at] = (u8)seconds;
        SRAM_BASE[(u8)(at + 1)] = (u8)(seconds >> 8);
    }
    SRAM_BASE[DUEL_SUM_OFF] = duel_sum();
    meta_close();
}

// The Records page's line and class select's title.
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

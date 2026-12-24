#pragma bank 30   /* moved off bank 37 to free room for caster_ai.c, which had spilled to bank 64 (2 MiB image) */
// Bank 37 (#572): main now pins the ending and fold-star files to bank 36.
// Title records page (SELECT on the title). Its strings and layout used to
// live in title.c, but title.c's bank 12 sits at the layout floor; one banked
// call from there keeps the page and frees the room the Boss Rush hook needs.

#include <gb/gb.h>
#include <gbdk/console.h>

#include "core/types.h"
#include "game/sram.h"
#include "game/title.h"
#include "render/text.h"

void title_records_render(void) BANKED {
    u16 runs = sram_meta_runs();
    u16 wins = sram_meta_wins();
    cls();
    gotoxy(5, 2);  text_write("- RECORDS -");
    // A run that ended with all nine Farfold relics (#256 slice 4). The
    // line appears only once earned, so the page does not announce it.
    if (sram_meta_flags() & META_FLAG_FARFOLD_CROWN) {
        gotoxy(3, 3); text_write("FARFOLD CROWN");
    }
    gotoxy(2, 5);  text_write("BEST SCORE "); text_u16(sram_meta_best());
    gotoxy(2, 7);  text_write("RUNS       "); text_u16(runs);
    gotoxy(2, 9);  text_write("WINS       "); text_u16(wins);
    gotoxy(2, 11); text_write("FALLEN     "); text_u16((u16)(runs - wins));
    {
        u16 bt = sram_meta_best_time();
        if (bt != 0xFFFF) {
            gotoxy(2, 13);
            text_write("FAST WIN   "); text_u16((u16)(bt / 60)); text_write(":");
            text_digit((u8)((bt % 60) / 10)); text_digit((u8)(bt % 10));
        }
    }
    gotoxy(2, 14); text_write("ONLY KNOWLEDGE");
    gotoxy(2, 15); text_write("PERSISTS.");
    gotoxy(1, 16); text_write("START  WATCH INTRO");
    gotoxy(0, 17); text_write("A HELP B BACK >RUSH");
}

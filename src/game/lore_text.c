#pragma bank 34
// Lane 14 lore text that runs outside the nearly-full screen banks.
// Lore A1: each vessel's spirit epithet (class select row 8, class accent)
// and vow (row 15, lavender). Both are the title's own couplets.

#include <gb/gb.h>
#include <gbdk/console.h>

#include "core/types.h"
#include "game/class_select.h"
#include "render/text.h"

BANKREF(class_select_draw_lore)

static const char *const cs_epithets[5] = {
    "FANG OF FLAME", "SCALE OF STONE", "WING OF SHADOW",
    "FIN OF TIDE", "STING OF BLOOM",
};

static const char *const cs_vows[5] = {
    "FANG GUARDS FLAME", "SCALE HOLDS STONE", "WING READS SHADOW",
    "FIN REMEMBERS TIDE", "STING DEFIES ROT",
};

void class_select_draw_lore(void) BANKED {
    u8 c = class_select_cursor < 5 ? class_select_cursor : 0;
    gotoxy(1, 8);  text_write(cs_epithets[c]);
    gotoxy(1, 15); text_write(cs_vows[c]);
}

#pragma bank 30
// Solmar changes his borrowed heroes mid-run (#1767): the Pack's KIT page.
// solmar_kit_input.c (bank 11) takes its keys and swaps the magic,
// solmar_swap.c (bank 18) swaps the attack, and solmar_settle.c (bank 34)
// clears up after that in the room. Four files because no bank has room for
// all of it.
//
// The page follows the B ITEMS page, for Solmar only. inventory_aim.c owns the
// Pack's page slot and hands input here while solmar_kit_open is set.

#include <gb/gb.h>
#include <gb/cgb.h>
#include <gbdk/console.h>

#include "content.h"
#include "core/types.h"
#include "game/class_select.h"
#include "game/inventory_frame.h"
#include "game/player.h"
#include "game/solmar.h"
#include "render/lcd_veil.h"
#include "render/obj_band.h"
#include "render/palette.h"
#include "render/text.h"

u8 solmar_kit_open;
u8 solmar_kit_row;      // 0 the attack hero, 1 the magic hero

static void hero_line(u8 y, u8 hero, u8 lit) {
    gotoxy(1, y);
    text_write(lit ? "> " : "  ");
    text_write(classes[hero].name);
    text_write("   ");   // over the end of a longer name
    inventory_attr_row(y, lit ? 1 : 2);
}

// class_select_row_text's A, PERK and B rows, and where they go here.
static const u8 kit_copy[3] = { 1, 3, 2 };
static const u8 kit_line[3] = { 6, 7, 10 };

void solmar_kit_draw(void) BANKED {
    u8 i;
    char line[CS_KIT_W + 1];
    // Class select's own kit copy (class_select_rows.c), read as Solmar's.
    class_select_cursor = SOLMAR_CURSOR;
    solmar_pick_atk = player.class_id;
    solmar_pick_mag = PLAYER_MAGIC_CLASS;
    hero_line(5, solmar_pick_atk, !solmar_kit_row);
    hero_line(9, solmar_pick_mag, solmar_kit_row);
    for (i = 0; i < 3; ++i) {
        class_select_row_text(kit_copy[i], line);
        gotoxy(1, kit_line[i]);
        text_write(line);
    }
}

typedef struct { u8 x, y; const char *s; } kit_text_t;
static const kit_text_t copy[] = {
    { 4,  0, " SOLMAR KIT " },
    { 4,  4, " ATTACK OF " },
    { 5,  8, " MAGIC OF " },
    { 1, 14, "UP DOWN  A OR B" },
    { 1, 15, "LEFT RIGHT HERO" },
    { 1, 16, "SEL SLOTS  B PLAY" },
};

void solmar_kit_enter(void) BANKED {
    u8 i;
    solmar_kit_open = 1;
    solmar_kit_row = 0;
    OBJ_HIDE();
    lcd_veil_up();
    cls();
    inventory_draw_pack_frames();
    for (i = 0; i < sizeof(copy) / sizeof(copy[0]); ++i) {
        gotoxy(copy[i].x, copy[i].y);
        text_write(copy[i].s);
    }
    palette_bg_fill_attrs(0);
    inventory_attr_row(0, 1);
    solmar_kit_draw();
    SHOW_BKG;
    lcd_veil_down();
}

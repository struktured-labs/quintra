#pragma bank 23
// PACK SLOTS page (#301). The Pack's 16 slots as an 8x2 grid of icons: the
// cursor names what a slot holds and whether it is a tool (A uses one) or a
// relic (always on while carried); holding A drops it (#300). Below, the
// EQUIPPED panel shows the A weapon, the B item, and the key items, which
// take no slot (#302) and so never appear in the grid.

#include <gb/gb.h>
#include <gb/cgb.h>
#include <gbdk/console.h>
#include <stdio.h>

#include "render/obj_band.h"
#include "audio/sfx.h"
#include "core/types.h"
#include "game/dungeon_tools.h"
#include "game/inventory.h"
#include "game/inventory_frame.h"
#include "game/inventory_slots.h"
#include "game/inventory_visual.h"
#include "game/pickup.h"
#include "game/spawn_reach.h"
#include "game/player.h"
#include "input/input.h"
#include "render/lcd_veil.h"
#include "render/palette.h"
#include "render/text.h"
#include "render/tiles.h"
#include "content.h"

BANKREF(inventory_slots_enter)

#define GRID_X      2     // first cell column; cells are 2x2 tiles
#define GRID_Y      2     // first row of cells; the second row is GRID_Y + 2
#define CELL_TILE   0xF2u // four box tiles, as the GEAR page's selection box
#define SPR_GRID    8     // OAM 8..23: one icon per slot
#define SPR_KEYS    24    // OAM 24..27: owned key items
#define SPR_A_ICON  4     // inventory_prepare_sprites() puts the A weapon in
#define SPR_B_ICON  5     // OAM 4 and the B item in OAM 5; reuse both
#define DROP_HOLD_FRAMES 40

// No WRAM of its own (the stack reserve has none to spare): the page runs
// over a paused room, so it borrows the reachability flood's scratch as the
// Compass does (spawn_reach.h). Rebuilt on every entry.
#define inventory_slots_cursor (SCRATCH_PACK_SLOTS[0])
#define drop_hold              (SCRATCH_PACK_SLOTS[1])
#define drop_armed             (SCRATCH_PACK_SLOTS[2])

// A one-pixel box in color 2: the cell outline. Palette 0 draws it dim,
// palette 1 (gold) marks the cursor.
static const u8 cell_tiles[4][16] = {
    { 0,0xFF, 0,0x80, 0,0x80, 0,0x80, 0,0x80, 0,0x80, 0,0x80, 0,0x80 },
    { 0,0xFF, 0,0x01, 0,0x01, 0,0x01, 0,0x01, 0,0x01, 0,0x01, 0,0x01 },
    { 0,0x80, 0,0x80, 0,0x80, 0,0x80, 0,0x80, 0,0x80, 0,0x80, 0,0xFF },
    { 0,0x01, 0,0x01, 0,0x01, 0,0x01, 0,0x01, 0,0x01, 0,0x01, 0,0xFF },
};

static const u8 key_ids[4] = {
    ITEM_ID_BOOMERANG, ITEM_ID_HOOKSHOT, ITEM_ID_MORNINGSTAR, ITEM_ID_BOMBS
};

static u8 *bg_map(void) {
    return (LCDC_REG & LCDCF_BG9C00) ? (u8 *)0x9C00 : (u8 *)0x9800;
}

static u8 cell_col(u8 slot) { return (u8)(GRID_X + (u8)((slot & 7) << 1)); }
static u8 cell_row(u8 slot) { return (u8)(GRID_Y + ((slot & 8) ? 2 : 0)); }

static u8 is_tool(u8 id) {
    return id == ITEM_ID_RIFT_BOMB || id == ITEM_ID_ECHO_CHIME
        || id == ITEM_ID_MIRROR_SHARD || id == ITEM_ID_ANTIDOTE;
}

// The pickup glyph for a Pack item id, the same art its floor or shop
// pickup shows. *prop gets the OAM attributes.
static u8 slot_icon(u8 id, u8 *prop) {
    static const u8 pacts[7] = {
        SPR_ITEM_SWIFT_FANG, SPR_ITEM_PHOENIX, SPR_ITEM_ECHO,
        SPR_ITEM_RICOCHET, SPR_ITEM_THORN, SPR_ITEM_DRUM, SPR_ITEM_FLASK
    };
    *prop = 3;
    if (id >= ITEM_ID_IRON_HEART && id <= ITEM_ID_BLOOD_SIGIL)
        return (u8)(SPR_ITEM_IRON_HEART + (u8)(id - ITEM_ID_IRON_HEART));
    if (id >= ITEM_ID_GLASS_FANG && id <= ITEM_ID_MOON_FLASK)
        return pacts[id - ITEM_ID_GLASS_FANG];
    if (id >= ITEM_ID_RIFT_BOMB && id <= ITEM_ID_MIRROR_SHARD)
        return (u8)(SPR_ITEM_RIFT_BOMB + (u8)(id - ITEM_ID_RIFT_BOMB));
    if (id == ITEM_ID_BLAST_SEED) return SPR_ITEM_BLAST_SEED;
    if (id == ITEM_ID_RIFT_LENS) return SPR_ITEM_RIFT_LENS;
    if (id == ITEM_ID_ANTIDOTE) {
        *prop = ANTIDOTE_ICON_PROP;
        return SPR_ITEM_ANTIDOTE;
    }
    return SPR_ITEM_ASCEND;
}

// #972: the same glyph for a relic dropped on the floor (pack_drop.c).
u8 pack_item_icon(u8 id) BANKED {
    u8 prop;
    return slot_icon(id, &prop);
}

static u8 key_icon(u8 id, u8 *prop) {
    *prop = 3;
    if (id == ITEM_ID_HOOKSHOT) return SPR_WAYGEAR_HOOK;
    if (id == ITEM_ID_MORNINGSTAR) { *prop = 11; return SPR_ITEM_MORNINGSTAR; }
    if (id == ITEM_ID_BOMBS) { *prop = SPR_BOMB_BAG_PROP; return SPR_ITEM_BOMB_BAG; }
    return SPR_ITEM_BOOMERANG;
}

static void attr_cells(u8 x, u8 y, u8 w, u8 h, u8 pal) {
    u8 row[20];
    u8 i, r;
    for (i = 0; i < w; ++i) row[i] = pal;
    VBK_REG = 1;
    for (r = 0; r < h; ++r) set_tiles(x, (u8)(y + r), w, 1, bg_map(), row);
    VBK_REG = 0;
}

static void clear_row(u8 y) {
    gotoxy(1, y); text_write("                  ");
    gotoxy(1, y);
}

static u8 used_slots(void) {
    u8 i, n = 0;
    for (i = 0; i < INVENTORY_SLOTS; ++i)
        if (player.inventory[i] != 0xFF) n++;
    return n;
}

static u8 copies(u8 id) {
    u8 i, n = 0;
    for (i = 0; i < INVENTORY_SLOTS; ++i)
        if (player.inventory[i] == id) n++;
    return n;
}

// Header count and the ITEM panel: everything that changes with the cursor
// or a drop. LCD-on safe (no DISPLAY_OFF), so moving the cursor never flashes.
static void draw_info(void) {
    u8 id = player.inventory[inventory_slots_cursor];
    u8 i, pal;
    u8 used = used_slots();
    gotoxy(1, 1); text_write("USED ");
    if (used < 10) text_putc('0');
    text_u16(used); text_write("/16");
    gotoxy(12, 1); text_write("SLOT ");
    if (inventory_slots_cursor < 9) text_putc('0');
    text_u16((u16)(inventory_slots_cursor + 1));
    for (i = 0; i < INVENTORY_SLOTS; ++i) {
        pal = (i == inventory_slots_cursor) ? 1 : 0;
        attr_cells(cell_col(i), cell_row(i), 2, 2, pal);
    }
    clear_row(8);
    if (id == 0xFF) {
        text_write("EMPTY");
        clear_row(9); text_write("PICK UP TO FILL");
        clear_row(10);
        return;
    }
    if (id == ITEM_ID_ANTIDOTE) text_write("ANTIDOTE   ");
    else inventory_write_item_name(id);
    i = copies(id);
    if (i > 1) { text_write(" X"); text_u16(i); }
    clear_row(9);
    text_write(is_tool(id) ? "TOOL  A USES ONE" : "RELIC  ALWAYS ON");
    clear_row(10); text_write("HOLD A  DROP IT");
}

static void place_grid_icons(void) {
    u8 i, id, tile, prop;
    for (i = 0; i < INVENTORY_SLOTS; ++i) {
        u8 s = (u8)(SPR_GRID + i);
        id = player.inventory[i];
        if (id == 0xFF) { move_sprite(s, 0, 0); continue; }
        tile = slot_icon(id, &prop);
        set_sprite_tile(s, tile);
        set_sprite_prop(s, prop);
        move_sprite(s, (u8)(12 + cell_col(i) * 8), (u8)(20 + cell_row(i) * 8));
    }
}

static void draw_equipped(void) {
    u8 i, n = 0, tile, prop;
    const char *name = "-";
    gotoxy(1, 13); text_write("A");
    gotoxy(5, 13);
    if (player.starter_weapon < N_ITEMS) name = items[player.starter_weapon].name;
    text_write(name);
    move_sprite(SPR_A_ICON, (u8)(8 + 3 * 8), (u8)(16 + 13 * 8));
    gotoxy(1, 14); text_write("B");
    gotoxy(5, 14); inventory_write_item_name(player.active_item);
    // The equipped B icon: gold, as the B ITEMS page marks it.
    set_sprite_prop(SPR_B_ICON,
        (u8)((get_sprite_prop(SPR_B_ICON) & 0x08) | 2));
    move_sprite(SPR_B_ICON, (u8)(8 + 3 * 8), (u8)(16 + 14 * 8));
    gotoxy(1, 15); text_write("KEYS");
    for (i = 0; i < 4; ++i) {
        u8 s = (u8)(SPR_KEYS + i);
        if (!PLAYER_HAS_KEY(key_ids[i])) { move_sprite(s, 0, 0); continue; }
        tile = key_icon(key_ids[i], &prop);
        if (key_ids[i] == player.active_item) prop = (u8)((prop & 0x08) | 2);
        set_sprite_tile(s, tile);
        set_sprite_prop(s, prop);
        move_sprite(s, (u8)(8 + (6 + n * 2) * 8), (u8)(16 + 15 * 8));
        n++;
    }
    if (!n) { gotoxy(6, 15); text_write("NONE"); }
}

static void draw_page(void) {
    u8 i;
    const u8 box[4] = { (u8)CELL_TILE, (u8)(CELL_TILE + 1),
        (u8)(CELL_TILE + 2), (u8)(CELL_TILE + 3) };
    drop_hold = 0;
    drop_armed = 0;
    lcd_veil_up();
    cls();
    inventory_draw_slot_frames();
    gotoxy(4, 0); text_write(" PACK SLOTS ");
    gotoxy(2, 7); text_write(" ITEM ");
    gotoxy(2, 12); text_write(" EQUIPPED ");
    gotoxy(1, 16); text_write("SEL GEAR  B PLAY");
    VBK_REG = 0;
    set_bkg_data(CELL_TILE, 4, cell_tiles[0]);
    for (i = 0; i < INVENTORY_SLOTS; ++i)
        set_tiles(cell_col(i), cell_row(i), 2, 2, bg_map(), box);

    // Palettes and every icon tile the Pack uses; then keep only the A/B
    // icons it placed and lay out this page's own sprites.
    inventory_prepare_sprites();
    for (i = 0; i < 40; ++i)
        if (i != SPR_A_ICON && i != SPR_B_ICON) move_sprite(i, 0, 0);
    palette_bg_fill_attrs(0);
    inventory_attr_row(0, 1);
    inventory_attr_row(7, 1);
    for (i = 8; i <= 10; ++i) inventory_attr_row(i, 2);
    inventory_attr_row(12, 3);
    for (i = 13; i <= 15; ++i) inventory_attr_row(i, 3);
    inventory_attr_row(16, 1);
    inventory_attr_row(17, 1);
    draw_info();
    draw_equipped();
    place_grid_icons();
    SHOW_BKG;
    lcd_veil_down_sprites();
}

void inventory_slots_enter(void) BANKED {
    inventory_slots_cursor = 0;
    draw_page();
}

u8 inventory_slots_tick(u8 pressed) BANKED {
    u8 id, tap;
    if (pressed & (J_START | J_B)) {
        sfx_play_cue(SFX_CUE_CANCEL);
        return INVENTORY_SLOTS_EXIT;
    }
    if (pressed & J_SELECT) return INVENTORY_SLOTS_NEXT;
    if (pressed & (J_LEFT | J_RIGHT | J_UP | J_DOWN)) {
        u8 c = inventory_slots_cursor;
        if (pressed & J_RIGHT) c = (u8)((c & 8) | ((c + 1) & 7));
        else if (pressed & J_LEFT) c = (u8)((c & 8) | ((c - 1) & 7));
        else c ^= 8;
        inventory_slots_cursor = c;
        drop_armed = 0;
        sfx_play(SFX_DOOR);
        draw_info();
        return INVENTORY_SLOTS_STAY;
    }
    // A: a tap uses a tool, a hold drops (#300). Only a press made on this
    // page counts, so A held while the page opened can never drop anything.
    if (pressed & J_A) { drop_armed = 1; drop_hold = 0; }
    if (!drop_armed) return INVENTORY_SLOTS_STAY;
    id = player.inventory[inventory_slots_cursor];
    if (input_keys & J_A) {
        if (drop_hold < DROP_HOLD_FRAMES && ++drop_hold == DROP_HOLD_FRAMES) {
            if (id != 0xFF && pickup_pack_drop(id)) {
                sfx_play(SFX_DOOR);
                draw_page();
            } else sfx_play(SFX_HURT);
        }
        return INVENTORY_SLOTS_STAY;
    }
    tap = (drop_hold < DROP_HOLD_FRAMES);
    drop_armed = 0;
    drop_hold = 0;
    if (!tap) return INVENTORY_SLOTS_STAY;
    if (id == 0xFF) { sfx_play(SFX_HURT); return INVENTORY_SLOTS_STAY; }
    if (!is_tool(id)) { sfx_play(SFX_TICK); return INVENTORY_SLOTS_STAY; }
    return dungeon_tools_use_id(id) == 2
        ? INVENTORY_SLOTS_EXIT : INVENTORY_SLOTS_STAY;
}

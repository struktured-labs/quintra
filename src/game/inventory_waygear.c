#pragma bank 37
// Bank 37 (#572): design-fold's title card and main's growth together left
// bank 12 under the 256-byte floor, and main filled bank 36 later. Every entry point is BANKED and every
// callee is BANKED or in the home bank, so nothing depended on bank 12.

#include <gb/gb.h>
#include <gb/cgb.h>
#include <gbdk/console.h>
#include <stdio.h>

#include "render/obj_band.h"
#include "audio/sfx.h"
#include "game/stage_perk.h"
#include "game/inventory_visual.h"
#include "game/inventory_waygear.h"
#include "game/curse.h"
#include "game/player.h"
#include "game/powerup.h"
#include "game/room.h"
#include "game/status.h"
#include "game/waygear.h"
#include "game/will.h"
#include "render/lcd_veil.h"
#include "render/palette.h"
#include "render/text.h"
#include "content.h"

static u8 waygear_cursor;

static const char *const waygear_names[WAYGEAR_COUNT] = {
    "TITAN GLOVE", "TIDE RAFT", "RIFT HOOK", "WORLDGLASS"
};

static const char *const waygear_short_names[WAYGEAR_COUNT] = {
    "GLOVE", "RAFT", "HOOK", "GLASS"
};

static const char *const waygear_rules[WAYGEAR_COUNT] = {
    "PASS RUNE BOULDERS", "CROSS RIVERS/LAKES", "GAPS + FALL RESCUE", "SEL+B SHIFT WORLD"
};

static const u8 selection_tiles[4][16] = {
    {255,255,128,128,128,128,128,128,128,128,128,128,128,128,128,128},
    {255,255,1,1,1,1,1,1,1,1,1,1,1,1,1,1},
    {128,128,128,128,128,128,128,128,128,128,128,128,128,128,255,255},
    {1,1,1,1,1,1,1,1,1,1,1,1,1,1,255,255},
};

static const char *const nature_names[5] = {
    "THORN CUT", "LIFT STONE", "CROSS GAPS", "DEEP WATER", "HIVE VENTS"
};

static const char *const pack_status_names[QSTATUS_COUNT] = {
    // #1293: Mute and Disarm name the button they take.
    "NORMAL", "POISON", "BURNING", "SLOWED", "STUNNED",
    "BLINDED", "CONFUSED", "NO B", "BRITTLE", "BLEEDING",
    "CURSED", "REGEN", "HASTE", "INVERTED", "NO A",
    "SEALED"
};

#define INV_FRAME_BASE ((u8)0xF6u)
#define INV_FRAME_H    ((u8)0xF6u)
#define INV_FRAME_VL   ((u8)0xF7u)
#define INV_FRAME_VR   ((u8)0xF8u)
#define INV_FRAME_TL   ((u8)0xF9u)
#define INV_FRAME_TR   ((u8)0xFAu)
#define INV_FRAME_BL   ((u8)0xFBu)
#define INV_FRAME_BR   ((u8)0xFCu)
#define INV_FRAME_TLJ  ((u8)0xFDu)
#define INV_FRAME_TRJ  ((u8)0xFEu)

static const u8 waygear_frame_tiles[9][16] = {
    { 0,0, 0,0, 0,0, 0xFF,0xFF, 0,0xFF, 0,0, 0,0, 0,0 },
    { 0x10,0x18, 0x10,0x18, 0x10,0x18, 0x10,0x18,
      0x10,0x18, 0x10,0x18, 0x10,0x18, 0x10,0x18 },
    { 0x08,0x18, 0x08,0x18, 0x08,0x18, 0x08,0x18,
      0x08,0x18, 0x08,0x18, 0x08,0x18, 0x08,0x18 },
    { 0,0, 0,0, 0,0, 0x1F,0x1F, 0x10,0x1F,
      0x10,0x18, 0x10,0x18, 0x10,0x18 },
    { 0,0, 0,0, 0,0, 0xF8,0xF8, 0x08,0xF8,
      0x08,0x18, 0x08,0x18, 0x08,0x18 },
    { 0x10,0x18, 0x10,0x18, 0x10,0x18, 0x1F,0x1F,
      0,0x1F, 0,0, 0,0, 0,0 },
    { 0x08,0x18, 0x08,0x18, 0x08,0x18, 0xF8,0xF8,
      0,0xF8, 0,0, 0,0, 0,0 },
    { 0x10,0x18, 0x10,0x18, 0x10,0x18, 0x1F,0x1F,
      0x10,0x1F, 0x10,0x18, 0x10,0x18, 0x10,0x18 },
    { 0x08,0x18, 0x08,0x18, 0x08,0x18, 0xF8,0xF8,
      0x08,0xF8, 0x08,0x18, 0x08,0x18, 0x08,0x18 },
};

static u8 *waygear_bg_map(void) {
    return (LCDC_REG & LCDCF_BG9C00) ? (u8 *)0x9C00 : (u8 *)0x9800;
}

static void frame_row(u8 y, u8 left, u8 right) {
    u8 row[20];
    u8 x;
    row[0] = left;
    for (x = 1; x < 19; ++x) row[x] = INV_FRAME_H;
    row[19] = right;
    set_tiles(0, y, 20, 1, waygear_bg_map(), row);
}

static void frame_sides(u8 y) {
    u8 tile = INV_FRAME_VL;
    set_tiles(0, y, 1, 1, waygear_bg_map(), &tile);
    tile = INV_FRAME_VR;
    set_tiles(19, y, 1, 1, waygear_bg_map(), &tile);
}

static void draw_frames(void) {
    u8 y;
    VBK_REG = 0;
    set_bkg_data(INV_FRAME_BASE, 9, waygear_frame_tiles[0]);
    frame_row(0, INV_FRAME_TL, INV_FRAME_TR);
    for (y = 1; y <= 3; ++y) frame_sides(y);
    frame_row(4, INV_FRAME_TLJ, INV_FRAME_TRJ);
    for (y = 5; y <= 7; ++y) frame_sides(y);
    frame_row(8, INV_FRAME_TLJ, INV_FRAME_TRJ);
    for (y = 9; y <= 12; ++y) frame_sides(y);
    frame_row(13, INV_FRAME_TLJ, INV_FRAME_TRJ);
    for (y = 14; y <= 16; ++y) frame_sides(y);
    frame_row(17, INV_FRAME_BL, INV_FRAME_BR);
}

static void attr_row(u8 y, u8 slot) {
    u8 attrs[20];
    u8 x;
    for (x = 0; x < 20; ++x) attrs[x] = slot;
    VBK_REG = 1;
    set_tiles(0, y, 20, 1, waygear_bg_map(), attrs);
    VBK_REG = 0;
}

static void write_beat_seconds(u8 beats) {
    text_u16((u16)(((u16)beats * 8u + 59u) / 60u));
    text_write("S");
}

static void write_frame_seconds(u8 frames) {
    text_u16((u16)(((u16)frames + 59u) / 60u));
    text_write("S");
}

void inventory_status_enter(void) BANKED {
    u8 i;
    OBJ_HIDE();
    lcd_veil_up();
    cls();
    draw_frames();
    gotoxy(6, 0); text_write(" STATUS ");
    gotoxy(4, 4); text_write(" CURSES ");
    gotoxy(4, 8); text_write(" TEMP FX ");
    gotoxy(5, 13); text_write(" NOTES ");
    gotoxy(1, 1); text_write("CONDITION ");
    text_write(player_status_kind < QSTATUS_COUNT
        ? pack_status_names[player_status_kind] : "NORMAL");
    if (player_status_kind != QSTATUS_NONE && player_status_ticks) {
        gotoxy(1, 2); text_write("REMAINS ");
        write_beat_seconds(player_status_ticks);
    } else { gotoxy(1, 2); text_write("NO SHORT CONDITION"); }
    gotoxy(1, 3);
    // #1293: the lingering Tired condition, in 8-frame beats (2 per step).
    if (STATUS_PLAYER_TIRED()) {
        text_write("TIRED   ");
        write_beat_seconds((u8)((player_tired - STATUS_TIRED_IMMUNE_STEPS) << 1));
    } else text_write("TIME PAUSED IN PACK");

    if (!player.curse_flags) {
        gotoxy(1, 6); text_write("NONE");
    } else {
        gotoxy(1, 5);
        if (player.curse_flags & CURSE_FRAIL) text_write("FRAIL ");
        if (player.curse_flags & CURSE_MISFORTUNE) text_write("MISFORTUNE");
        gotoxy(1, 6);
        if (player.curse_flags & CURSE_DULL) text_write("DULL ");
        if (player.curse_flags & CURSE_HUNGER) text_write("HUNGER ");
        gotoxy(1, 7);
        if (player.curse_flags & CURSE_TIMED_MASK) {
            text_write("TIMED "); text_u16(player.curse_rooms);
            text_write(" ROOMS");
        } else text_write("UNTIL CLEANSED");
    }
    gotoxy(1, 9); text_write("SURGE   ");
    if (room_weapon_surge_ticks) write_beat_seconds(room_weapon_surge_ticks);
    else text_write("-");
    gotoxy(1, 10); text_write("ASCEND  ");
    if (room_transform_ticks) write_beat_seconds(room_transform_ticks);
    else text_write("-");
    gotoxy(1, 11); text_write("SHIELD  ");
    if (player.shield_timer) write_frame_seconds(player.shield_timer);
    else text_write("-");
    gotoxy(1, 12);
    if (powerup_pack_line()) {
        /* name + seconds; hides signature FX only while a power-up is up */
    } else if (will_corvin_mark_ticks) {
        text_write("RAVEN   "); write_frame_seconds(will_corvin_mark_ticks);
    } else if (will_vespine_swarm_ticks) {
        text_write("SWARM   "); write_frame_seconds(will_vespine_swarm_ticks);
    } else text_write("SIGNATURE FX  -");
    gotoxy(1, 14); text_write("GREEN/GOLD = BOON");
    gotoxy(1, 15); text_write("RED/VIOLET = HARM");
    gotoxy(1, 16); text_write("SEL HELP  B RETURN");
    stage_perk_pack_rows();   // row 17: Farfold relics (#256)
    palette_bg_fill_attrs(0);
    attr_row(0, 1); attr_row(4, 1); attr_row(8, 2);
    for (i = 9; i <= 12; ++i) attr_row(i, 2);
    attr_row(13, 3);
    for (i = 14; i <= 16; ++i) attr_row(i, 3);
    attr_row(17, 1);
    SHOW_BKG;
    lcd_veil_down();
}

static void draw_page(void) {
    u8 i;
    lcd_veil_up();
    cls();
    draw_frames();
    gotoxy(4, 0); text_write(" WAYGEAR ");
    gotoxy(5, 4); text_write(" NATURE ");
    gotoxy(6, 8); text_write(" LOADOUT ");
    gotoxy(6, 13); text_write(" RULE ");
    gotoxy(1, 1); text_write(PLAYER_IS_SOLMAR ? "SOLMAR"   /* #1302 */
        : player.class_id < N_CLASSES ? classes[player.class_id].name : "?");
    gotoxy(1, 2); text_write("INNATE ");
    text_write(player.class_id < 5 ? nature_names[player.class_id] : "?");
    gotoxy(1, 5); text_write("OWNED = ALWAYS ON");
    gotoxy(1, 6); text_write("VIEW ");
    text_write((player.waygear_owned & WAYGEAR_BIT(waygear_cursor))
        ? waygear_names[waygear_cursor] : "LOCKED GEAR");
    gotoxy(1, 7); text_write("GLASS: SEL+B SHIFT");

    inventory_prepare_sprites();
    for (i = 0; i < 10; ++i) move_sprite(i, 0, 0);
    set_bkg_data(0xF2, 4, selection_tiles[0]);
    for (i = 0; i < WAYGEAR_COUNT; ++i) {
        u8 col = (i & 1) ? 10 : 1;
        u8 row = (i & 2) ? 11 : 9;
        gotoxy((u8)(col + 3), row);
        text_write((player.waygear_owned & WAYGEAR_BIT(i))
            ? waygear_short_names[i] : "LOCK");
        if (i == waygear_cursor) {
            const u8 frame[4] = {0xF2, 0xF3, 0xF4, 0xF5};
            set_tiles(col, row, 2, 2, waygear_bg_map(), frame);
        }
        set_sprite_tile((u8)(4 + i), (u8)(SPR_WAYGEAR_GLOVE + i));
        set_sprite_prop((u8)(4 + i),
            (player.waygear_owned & WAYGEAR_BIT(i)) ? 3 : 1);
        move_sprite((u8)(4 + i), (u8)(12 + col * 8), (u8)(20 + row * 8));
    }
    gotoxy(1, 14); text_write(waygear_rules[waygear_cursor]);
    gotoxy(1, 15); text_write("D PAD VIEW GEAR");
    gotoxy(1, 16); text_write("SEL STATUS  B BACK");
    gotoxy(2, 17); text_write("EXPLORE. REMEMBER");
    palette_bg_fill_attrs(0);
    attr_row(0, 1); attr_row(4, 1); attr_row(8, 2);
    for (i = 9; i <= 12; ++i) attr_row(i, 2);
    attr_row(13, 3);
    for (i = 14; i <= 16; ++i) attr_row(i, 3);
    attr_row(17, 1);
    SHOW_BKG;
    lcd_veil_down_sprites();
}

void inventory_waygear_enter(void) BANKED {
    waygear_cursor = (u8)(player.waygear_equipped & 0x0Fu) < WAYGEAR_COUNT
        ? (u8)(player.waygear_equipped & 0x0Fu) : 0;
    draw_page();
}

u8 inventory_waygear_tick(u8 pressed) BANKED {
    if (pressed & (J_START | J_B)) return INVENTORY_WAYGEAR_EXIT;
    if (pressed & J_SELECT) return INVENTORY_WAYGEAR_PACK;
    if (pressed & (J_UP | J_DOWN | J_LEFT | J_RIGHT)) {
        waygear_cursor ^= (pressed & (J_UP | J_DOWN)) ? 2 : 1;
        sfx_play(SFX_DOOR);
        draw_page();
    } else if (pressed & J_A) {
        if (player.waygear_owned & WAYGEAR_BIT(waygear_cursor)) {
            sfx_play_rune(4);
        } else {
            sfx_play(SFX_HURT);
        }
        draw_page();
    }
    return INVENTORY_WAYGEAR_STAY;
}

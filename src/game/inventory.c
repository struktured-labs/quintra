#pragma bank 14
// Zelda/Ultima-shaped PACK panel. START pauses into one framed visual page:
// hero portrait, vitals, equipped A/B verbs, quest, tools, and Oath. It
// returns through room_resume so opening the panel never regenerates a room.

#include <gb/gb.h>
#include <gb/cgb.h>
#include <gbdk/console.h>
#include <gbdk/font.h>
#include <stdio.h>

#include "render/obj_band.h"
#include "audio/sfx.h"
#include "core/types.h"
#include "game/inventory.h"
#include "game/title.h"
#include "game/boss_rush.h"
#include "game/inventory_copy.h"
#include "game/inventory_visual.h"
#include "game/inventory_aim.h"
#include "game/inventory_frame.h"
#include "game/inventory_waygear.h"
#include "game/inventory_slots.h"
#include "game/dungeon_tools.h"
#include "game/curse.h"
#include "game/dungeon_law.h"
#include "game/oath_arts.h"
#include "game/player.h"
#include "game/pickup.h"
#include "game/projectile.h"
#include "game/room.h"
#include "game/run_state.h"
#include "game/status.h"
#include "game/vignette.h"
#include "game/will.h"
#include "render/palette.h"
#include "render/text.h"
#include "content.h"

BANKREF(inventory_enter)

static u8 inventory_page;
u8 player_penta_aim = 1;

static const u16 inv_palette[4] = {
    BGR555( 1,  2,  6), BGR555( 6,  9, 18),
    BGR555(18, 21, 28), BGR555(31, 31, 31),
};
static const u16 inv_gold_bg[4] = {
    BGR555( 1,  2,  6), BGR555(13,  8,  1),
    BGR555(25, 18,  4), BGR555(31, 29, 16),
};
static const u16 inv_magic_bg[4] = {
    BGR555( 1,  2,  6), BGR555( 8,  3, 15),
    BGR555(18,  8, 27), BGR555(29, 22, 31),
};
static const u16 inv_quest_bg[4] = {
    BGR555( 1,  2,  6), BGR555( 3, 10,  6),
    BGR555( 8, 22, 12), BGR555(24, 31, 20),
};

// Dedicated 2bpp rails replace the old literal '+', '-' and '|' glyphs.
// Bright inner strokes and a darker one-pixel bevel make the four PACK
// regions read as one carved interface on color, grayscale, and IPS panels.
static const char *class_name(u8 id) {
    if (id < N_CLASSES) return classes[id].name;
    return "?";
}

// stage_names now comes from the generated stage tables (stages.h).

// Class passive perk names, indexed by class id (see player.c/room.c
// for the mechanics each one drives).
// items[] is keyed by array position but item.id != index beyond the 5
// starters — resolve the real entry by id (small table, linear scan is fine).
static const char *item_name_by_id(u16 id) {
    u8 i;
    if (id == ITEM_ID_BOOMERANG) return "BOOMERANG";
    if (id == ITEM_ID_HOOKSHOT) return "HOOKSHOT";
    if (id == ITEM_ID_MORNINGSTAR) return "MORNINGSTAR";
    if (id == ITEM_ID_BOMBS) return "BOMB BAG";
    // Shop relics with no generated item entry (ids 32..38), for the Pack's
    // GEAR row (#300).
    if (id >= ITEM_ID_GLASS_FANG && id <= ITEM_ID_MOON_FLASK) {
        static const char *const pact_names[7] = {
            "GLASS FANG", "PHOENIX", "ECHO PRISM", "RICOCHET",
            "THORN CROWN", "WAR DRUM", "MOON FLASK",
        };
        return pact_names[id - ITEM_ID_GLASS_FANG];
    }
    for (i = 0; i < N_ITEMS; ++i) {
        if (items[i].id == id) return items[i].name;
    }

    return "-";
}

// The pause screen is only 20 columns wide. Full item descriptions belong in
// content and shop context; these are one-line action reminders that never
// clip or repeat the B label already shown above.
static const char *const active_tips[5] = {
    "HOLD: FLAME WARD",  // Moonfire, item id 10
    "HOLD: STONESKIN",   // Thunder, 11
    "HOLD: SHADOW VEIL", // Hex, 12
    "HOLD: CURE 5 MP",   // Blizzard, 13
    "HOLD THORN MIRROR", // Bramble, 14
};

static const char *active_tip_by_id(u16 id) {
    if (id == ITEM_ID_BOOMERANG) return "STUN AND FETCH";
    if (id == ITEM_ID_HOOKSHOT) return "LATCH AND PULL";
    if (id == ITEM_ID_MORNINGSTAR) return "SWING AROUND YOU";
    if (id == ITEM_ID_BOMBS) return "2 MP THROW OR DROP";
    return (id >= 10 && id < 15) ? active_tips[id - 10] : "SEE SIG";
}

static const char *item_name_by_index(u8 index) {
    return index < N_ITEMS ? items[index].name : "-";
}

static void write_field(const char *s, u8 width) {
    while (width && *s) { text_putc(*s++); width--; }
    while (width--) putchar(' ');
}

// The Pack's GEAR row (dungeon_tools.c) names a relic through here: the
// name tables live in this bank.
void inventory_write_item_name(u8 id) BANKED {
    write_field(item_name_by_id(id), 11);
}

/* inventory_aim_enter lives in inventory_aim.c (bank 22). */

static void inventory_help_enter(void) {
    u8 i;
    DISPLAY_OFF;
    OBJ_HIDE();
    cls();
    inventory_draw_pack_frames();
    gotoxy(5, 0); text_write(" COMBAT ");
    gotoxy(5, 4); text_write(" SIGNATURE ");
    gotoxy(5, 8); text_write(" SPIRIT ");
    gotoxy(4, 13); text_write(" EQUIPMENT ");

    gotoxy(1, 1); text_write("A  PRIMARY WEAPON");
    gotoxy(2, 2); write_field(item_name_by_index(player.starter_weapon), 16);
    gotoxy(1, 3); text_write("RED ORB + A = SWAP");

    gotoxy(1, 5); text_write("B SELECTED WEAPON");
    gotoxy(2, 6); write_field(item_name_by_id(player.active_item), 16);
    gotoxy(1, 7); text_write("CHANGE: PACK SELECT");

    gotoxy(1, 9); text_write("A+B OATH: 2 MP");
    gotoxy(1, 10); text_write("FULL MP: CONVERGE");
    gotoxy(1, 11); text_write("NO A: SPD FILLS W");
    gotoxy(1, 12); text_write("NEXT A SPENDS WILL");

    gotoxy(1, 14); text_write("WEAPONS: ORB + A");
    gotoxy(1, 15); text_write(vignette_cutscenes_off()
        ? "A  CUTSCENES OFF" : "A  CUTSCENES ONCE");
    gotoxy(1, 16); text_write("SEL PACK B RETURN");

    palette_bg_fill_attrs(0);
    inventory_attr_row(0, 1); inventory_attr_row(4, 1); inventory_attr_row(8, 2);
    for (i = 9; i <= 12; ++i) inventory_attr_row(i, 2);
    inventory_attr_row(13, 3);
    for (i = 14; i <= 16; ++i) inventory_attr_row(i, 3);
    inventory_attr_row(17, 1);
    SHOW_BKG;
    DISPLAY_ON;
}

// One progression-aware line turns the Pack into a useful "what do I do
// next?" screen. In particular, calling the stage key only a Sigil made its
// purpose opaque to a first-time player even after the Compass correctly
// marked its room. Every phrase fits the physical 20-column LCD exactly.
void inventory_enter(void) {
    u8 i;
    inventory_page = 0;
    DISPLAY_OFF;
    VBK_REG = 0;
    OBJ_HIDE();
    HIDE_WIN;
    palette_bg_load(0, inv_palette);
    palette_bg_load(1, inv_gold_bg);
    palette_bg_load(2, inv_magic_bg);
    palette_bg_load(3, inv_quest_bg);
    palette_bg_load(7, inv_palette);

    font_init();
    { font_t f = font_load(font_min); font_set(f); }
    // A B item the picker has not shown yet: START opens on B ITEMS, so
    // the first look at a Hookshot is the page that equips it (#71).
    if (PLAYER_NEW_B_ITEMS()) {
        inventory_prepare_sprites();
        inventory_page = 4;
        inventory_aim_enter();
        return;
    }
    cls();

    inventory_draw_pack_frames();
    gotoxy(5, 0); text_write(" QUINTRA ");
    gotoxy(5, 4); text_write(" VITALS ");
    gotoxy(7, 8); text_write(" ARMS ");
    gotoxy(2, 13); text_write(" QUEST ");
    // The run's difficulty stays visible even when the vitals label is
    // busy naming a status, curse, or boost.
    gotoxy(1, 17); text_write("A USE  HOLD A DROP");
    inventory_prepare_sprites();

    // Solmar's own name, not his attack hero's (#1302).
    gotoxy(4, 1);
    write_field(PLAYER_IS_SOLMAR ? "SOLMAR" : class_name(player.class_id), 7);
    if (player_status_kind != QSTATUS_NONE) status_draw_pack_label();
    else if (player.curse_flags) curse_draw_pack_label();
    else if (room_weapon_surge_ticks || room_transform_ticks
        || player.shield_timer || will_corvin_mark_ticks
        || will_vespine_swarm_ticks) {
        gotoxy(12, 1); text_write("BOOSTED");
    }
    else { gotoxy(12, 1); text_write(RUN_IS_EASY() ? "EASY" : "NORMAL"); }
    {
        // bosses_beaten rises on the killing blow, but the cleared arena
        // still belongs to that Colossus until its exit is crossed (same
        // rule as room_stage()). Display only; progression is untouched.
        u8 n = run_state.bosses_beaten;
        if (!run_state.world_mode && run_state_was_cleared_boss()) n--;
        gotoxy(4, 2);
        if (run_state.world_mode) {
            text_write("RIFTWILD");
        } else if (RUN_ROOM_IS_TOWN(run_state.room_counter)) {
            text_write("VILLAGE");
        } else {
            text_write("STAGE ");
            text_u16((u16)(n + 1));
        }
        gotoxy(1, 3); write_field(stage_names[(u8)(n % 9)], 17);
    }
    dungeon_law_draw_pack();

    gotoxy(1, 5); text_write("HP "); text_u16((u16)player.hp);
    text_write("/"); text_u16((u16)player.hp_max);
    gotoxy(11, 5); text_write("MP "); text_u16((u16)player.mp);
    text_write("/"); text_u16((u16)player.mp_max);
    gotoxy(1, 6); text_write("ATK "); text_u16((u16)(STATUS_PLAYER_ATK_MODIFIED()
        ? status_player_effective_stat(QSTATUS_STAT_ATK) : player.atk));
    gotoxy(7, 6); text_write("DEF "); text_u16((u16)(STATUS_PLAYER_INVERTED()
        ? status_player_effective_stat(QSTATUS_STAT_DEF) : player.def));
    gotoxy(13, 6); text_write("SPD "); text_u16((u16)(STATUS_PLAYER_SPD_MODIFIED()
        ? status_player_effective_stat(QSTATUS_STAT_SPD) : player.spd));
    gotoxy(1, 7); text_write("LCK "); text_u16((u16)(STATUS_PLAYER_INVERTED()
        ? status_player_effective_stat(QSTATUS_STAT_LCK) : player.lck));
    gotoxy(9, 7); text_u16((u16)player.coins);
    gotoxy(13, 7); text_write("W ");
    text_u16(player.will_level); text_putc('/'); text_u16(WILL_LEVEL_CAP);

    gotoxy(1, 9); text_write("A");
    gotoxy(5, 9); write_field(item_name_by_index(player.starter_weapon), 13);
    gotoxy(2, 10);
    inventory_write_weapon_tip(player.starter_weapon);
    gotoxy(1, 11); text_write("B");
    gotoxy(5, 11); write_field(item_name_by_id(player.active_item), 13);
    gotoxy(2, 12);
    text_write(active_tip_by_id(player.active_item));
    inventory_write_current_goal();
    dungeon_tools_pack_focus();
    dungeon_tools_draw_pack();
    oath_arts_draw_pack();

    palette_bg_fill_attrs(0);
    inventory_attr_row(0, 1); inventory_attr_row(4, 1); inventory_attr_row(8, 2);
    for (i = 9; i <= 12; ++i) inventory_attr_row(i, 2);
    inventory_attr_row(13, 3);
    for (i = 14; i <= 16; ++i) inventory_attr_row(i, 3);
    inventory_attr_row(17, 1);
    SHOW_SPRITES;
    SHOW_BKG;
    DISPLAY_ON;
}

void inventory_exit(void) {
    u8 i;
    for (i = 0; i < 40; ++i) move_sprite(i, 0, 0);
    OBJ_HIDE();
}

screen_id_t inventory_tick(u8 keys, u8 pressed) {
    u8 tool_action, gear_action;
    // Hold UP and tap START on Pack to draft a fresh campaign.
    if (inventory_page == 6) {
        screen_id_t next = title_cheat_tick(pressed);
        if (next != SCREEN_TITLE) return next;
        inventory_enter();
        return SCREEN_SELF;
    }
    if (!inventory_page && (pressed & J_START) && (keys & J_UP) && !rush_active) {
        inventory_page = 6;
        OBJ_HIDE();
        title_cheat_begin();
        return SCREEN_SELF;
    }
    if (inventory_page) {
        if (inventory_page == 4) {
            u8 aim = inventory_aim_tick(pressed);
            if (aim == 1) {
                sfx_play_cue(SFX_CUE_CONFIRM);
                room_request_resume();
                return SCREEN_ROOM;
            }
            if (aim == 2) {
                inventory_page = 5;
                inventory_slots_enter();
            }
            return SCREEN_SELF;
        }
        if (inventory_page == 5) {
            u8 act = inventory_slots_tick(pressed);
            if (act == INVENTORY_SLOTS_EXIT) {
                room_request_resume();
                return SCREEN_ROOM;
            }
            if (act == INVENTORY_SLOTS_NEXT) {
                inventory_page = 1;
                inventory_waygear_enter();
            }
            return SCREEN_SELF;
        }
        if (inventory_page == 3) {
            if (pressed & (J_START | J_B)) {
                sfx_play_cue(SFX_CUE_CANCEL);
                room_request_resume();
                return SCREEN_ROOM;
            }
            if (pressed & J_SELECT) {
                inventory_enter();
                return SCREEN_SELF;
            }
            // A only. This used to be LEFT/RIGHT, which a stray d-pad press
            // while paging the Pack flipped for good: the setting is in the
            // lifetime save, so stage vignettes then never played again (#303).
            if (pressed & J_A) {
                vignette_toggle_cutscenes();
                sfx_play(SFX_TICK);
                inventory_help_enter();
                return SCREEN_SELF;
            }
            return SCREEN_SELF;
        }
        if (inventory_page == 2) {
            if (pressed & (J_START | J_B)) {
                sfx_play_cue(SFX_CUE_CANCEL);
                room_request_resume();
                return SCREEN_ROOM;
            }
            if (pressed & J_SELECT) {
                inventory_page = 3;
                inventory_help_enter();
                return SCREEN_SELF;
            }
            return SCREEN_SELF;
        }
        gear_action = inventory_waygear_tick(pressed);
        if (gear_action == INVENTORY_WAYGEAR_EXIT) {
            sfx_play_cue(SFX_CUE_CANCEL);
            room_request_resume();
            return SCREEN_ROOM;
        }
        if (gear_action == INVENTORY_WAYGEAR_PACK) {
            inventory_page = 2;
            inventory_status_enter();
            return SCREEN_SELF;
        }
        return SCREEN_SELF;
    }
    if (pressed & (J_START | J_B)) {
        sfx_play_cue(SFX_CUE_CANCEL);
        room_request_resume();
        return SCREEN_ROOM;
    }
    if (pressed & J_SELECT) {
        inventory_page = 4;
        inventory_aim_enter();
        return SCREEN_SELF;
    }
    if (oath_arts_pack_input(pressed)) return SCREEN_SELF;
    tool_action = dungeon_tools_pack_input(pressed);
    if (tool_action == 2) {
        room_request_resume();
        return SCREEN_ROOM;
    }
    // A drop changes vitals and the slot count: draw the page afresh.
    if (tool_action == 3) inventory_enter();
    return SCREEN_SELF;
}

void inventory_draw(void) {}

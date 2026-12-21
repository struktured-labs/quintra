#pragma bank 23

#include <gb/gb.h>

#include "audio/sfx.h"
#include "core/types.h"
#include "game/claw_forms.h"
#include "game/entity.h"
#include "game/pickup.h"
#include "game/player.h"
#include "game/room.h"
#include "game/run_state.h"
#include "render/class_palettes.h"
#include "render/hud.h"
#include "game/hue_mimic.h"
#include "render/palette.h"
#include "render/tiles.h"
#include "content.h"

u8 room_appearance_tier;
static u8 room_appearance_weapon = 0xFF;
u8 room_gear_flash_ticks;

// A gear-tier rise blinks the hero white for GEAR_FLASH_FRAMES while the HUD
// names the cause and the new tier (#254). Existing tiles; one OBJ palette.
#define GEAR_FLASH_FRAMES 24
static const u16 gear_flash_palette[4] = {
    BGR555( 0,  0,  0),
    BGR555(31, 31, 31),
    BGR555(20, 20, 24),
    BGR555(31, 31, 31),
};

// Items the run spends (tools, Antidote, Phoenix Thread). They do not count
// toward the look: using one used to drop the hero a colour at the next door
// with no word or sound (#254).
static u8 spendable(u8 id) {
    return id == ITEM_ID_ANTIDOTE || id == ITEM_ID_PHOENIX_THREAD
        || (u8)(id - ITEM_ID_RIFT_BOMB) <= (u8)(ITEM_ID_MIRROR_SHARD
            - ITEM_ID_RIFT_BOMB);
}

static u8 progression_tier(void) {
    u8 i, id;
    u8 relics = 0;
    for (i = 0; i < INVENTORY_SLOTS; ++i) {
        id = player.inventory[i];
        if (id != 0xFF && !spendable(id)) relics++;
    }
    // Key items left the Pack (#302) but still count toward the look.
    for (i = player.waygear_owned >> 4; i; i >>= 1) relics += i & 1;
    if (run_state.bosses_beaten >= 6 || relics >= 6) return 3;
    if (run_state.bosses_beaten >= 3 || relics >= 3) return 2;
    if (run_state.bosses_beaten >= 1 || relics >= 1) return 1;
    return 0;
}

// Thresholds shared by progression_tier: 1, 3 and 6 for tiers 1, 2, 3.
static u8 gear_cause_word(u8 tier) {
    u8 need = tier == 1 ? 1 : (tier == 2 ? 3 : 6);
    return (u8)((run_state.bosses_beaten >= need ? NW_BOSS1 : NW_RELIC1)
        + tier - 1);
}

u8 player_has_claw_sword(void) BANKED {
    return (u8)(player.class_id == 0 && player.starter_weapon < N_ITEMS
        && items[player.starter_weapon].id == 0u);
}

static u8 weapon_palette_kind(void) {
    u16 id = player.starter_weapon < N_ITEMS
        ? items[player.starter_weapon].id : 0;
    // Starters 0..4 (Claw, Tail Spike, Feather, Bubble, Stinger) each own
    // a row (#508); alternates keep the shared ranged/steel/flail/spear.
    static const u8 starter_row[5] = { 1, 4, 5, 6, 7 };
    if (id == 30u) return 2; // Rift Flail
    if (id == 31u) return 3; // Astral Spear
    // Claw Sword forms (#210): steel, then rows 8..10 as the form grows.
    if (id == 0u && CLAW_FORM()) return (u8)(7u + CLAW_FORM());
    if (id < 5u) return starter_row[id];
    return 0;
}

void room_refresh_player_appearance(u8 celebrate) BANKED {
    u8 tier = progression_tier();
    u8 weapon_changed = room_appearance_weapon != player.starter_weapon;
    u8 old_tier = room_appearance_tier;
    u8 tier_changed = old_tier != tier;
    u8 class_id = player.class_id < 5 ? player.class_id : 0;
    room_appearance_tier = tier;
    room_appearance_weapon = player.starter_weapon;
    // A plain reload (door, portal, end of another effect) ends the blink.
    if (!celebrate) room_gear_flash_ticks = 0;
    // Bank 7 tables: load them from bank 7, never dereference here (#347).
    class_palette_load_hero(class_id, tier, weapon_palette_kind());
    // A palette restore after a spell needs no VRAM writes.
    // A drop back to tier one must restore the original top tiles too.
    if (tier_changed && (tier >= 2 || old_tier >= 2))
        gear_art_load(tier, 0);
    tiles_load_weapon_sprite(player.starter_weapon);
    tiles_load_shield_sprite(class_id);
    if (celebrate && (tier_changed || weapon_changed)) {
        if (tier > old_tier) {
            // Cause, then effect: RELIC3 / BOSS 3, then GEAR 2.
            hud_show_word(gear_cause_word(tier));
            hud_show_word((u8)(NW_GEAR1 - 1 + tier));
            gear_sparks();
            sfx_play_gear();
            palette_obj_load(1, gear_flash_palette);
            room_gear_flash_ticks = GEAR_FLASH_FRAMES;
        } else {
            fx_spawn(SPR_FX_IMPACT, 0x06,
                (i16)player.x - 3, (i16)player.y - 3, 14);
            fx_spawn(SPR_FX_IMPACT, 0x06,
                (i16)player.x + 11, (i16)player.y + 9, 18);
            sfx_play_equip();
        }
    }
}

// The Hue Mimic (hue_mimic.c) shows the hero's starting colour on OBJ 1
// while it is open, then puts the earned tier back. Palette only.
void room_hero_palette_tier(u8 tier) BANKED {
    u8 class_id = player.class_id < 5 ? player.class_id : 0;
    class_palette_load_hero(class_id, tier, weapon_palette_kind());
}

// Blink white on 4-frame beats, then settle on the new tier's palette.
void room_gear_flash_tick(void) BANKED {
    u8 class_id = player.class_id < 5 ? player.class_id : 0;
    if (hue_obj1_dirty) hue_mimic_watch();
    if (!room_gear_flash_ticks) return;
    room_gear_flash_ticks--;
    if (room_gear_flash_ticks && (room_gear_flash_ticks & 4))
        palette_obj_load(1, gear_flash_palette);
    else if (!room_gear_flash_ticks || (room_gear_flash_ticks & 3) == 3)
        class_palette_load_hero(class_id, room_appearance_tier,
            weapon_palette_kind());
}

void room_spawn_shield_aura(void) BANKED {
    // Matches the catch radius in combat.c; the gear tier is cosmetic.
    u8 radius = player.class_id == 3 ? 14 : 10;
    fx_spawn(SPR_SHIELD_AURA, 1,
        (i16)player.x + 4
            + ((player.shield_timer & 8) ? radius : -(i16)radius),
        (i16)player.y + 4
            + ((player.shield_timer & 16) ? radius : -(i16)radius),
        8);
}

#pragma bank 23

#include <gb/gb.h>

#include "audio/sfx.h"
#include "core/types.h"
#include "game/entity.h"
#include "game/pickup.h"
#include "game/player.h"
#include "game/room.h"
#include "game/run_state.h"
#include "render/class_palettes.h"
#include "render/hud.h"
#include "render/palette.h"
#include "render/tiles.h"
#include "content.h"

u8 room_appearance_tier;
static u8 room_appearance_weapon = 0xFF;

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

static u8 weapon_palette_kind(void) {
    u16 id = player.starter_weapon < N_ITEMS
        ? items[player.starter_weapon].id : 0;
    if (id == 30u) return 2; // Rift Flail
    if (id == 31u) return 3; // Astral Spear
    if (id == 0u || id == 1u || id == 4u) return 1;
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
    // Bank 7 tables: load them from bank 7, never dereference here (#347).
    class_palette_load_hero(class_id, tier, weapon_palette_kind());
    tiles_load_weapon_sprite(player.starter_weapon);
    tiles_load_shield_sprite(class_id);
    if (celebrate && (tier_changed || weapon_changed)) {
        fx_spawn(SPR_FX_IMPACT, 0x06,
            (i16)player.x - 3, (i16)player.y - 3, 14);
        fx_spawn(SPR_FX_IMPACT, 0x06,
            (i16)player.x + 11, (i16)player.y + 9, 18);
        // A new colour gets its own name and chime, not the weapon-swap
        // ping (#254). The reward chime also plays through a melody lock.
        if (tier > old_tier) {
            hud_show_word((u8)(NW_GEAR1 - 1 + tier));
            sfx_play_reward(SFX_REWARD_SIGIL);
        } else {
            sfx_play_equip();
        }
    }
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

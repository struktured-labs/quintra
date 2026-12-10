#pragma bank 24

// Low-frequency world fixtures and temporary-reward constructors. Keeping
// these wrappers out of the combat pickup bank preserves emergency headroom;
// their shared pickup_spawn transaction remains authoritative.

#include <gb/gb.h>

#include "core/types.h"
#include "game/entity.h"
#include "game/pickup.h"
#include "render/tiles.h"
#include "content.h"

void pickup_spawn_surge(fix8_t x, fix8_t y) BANKED {
    u8 idx = pickup_spawn(PICKUP_SURGE, x, y);
    if (idx != 0xFF) {
        entities[idx].sprite_tile = SPR_ITEM_SURGE;
        entities[idx].palette = 0x06;
        entities[idx].state_timer = 255;
    }
}

u8 pickup_spawn_waygear(u8 gear, fix8_t x, fix8_t y) BANKED {
    u8 idx = pickup_spawn(PICKUP_WAYGEAR, x, y);
    if (idx != 0xFF) {
        entities[idx].ai_data[1] = gear;
        entities[idx].sprite_tile = (u8)(SPR_WAYGEAR_GLOVE + gear);
        entities[idx].palette = 0x06;
        entities[idx].state_timer = 255;
        entities[idx].hitbox = 0x88;
    }
    return idx;
}

u8 pickup_spawn_riftwell(fix8_t x, fix8_t y) BANKED {
    u8 idx = pickup_spawn(PICKUP_RIFTWELL, x, y);
    if (idx != 0xFF) {
        entities[idx].sprite_tile = SPR_SURGE_ORB;
        entities[idx].palette = 0x06;
        entities[idx].hitbox = 0x88;
        entities[idx].state_timer = 0;
    }
    return idx;
}

// Each weapon orb shows its own bank-1 glyph (#507). Content ids 0..4 are the
// five class starters, 30 and 31 the rare Rift Flail and Astral Spear. Any
// other weapon keeps the generic bank-0 glyph.
static u8 weapon_glyph(u8 weapon_index) {
    u16 id = items[weapon_index].id;
    if (id <= 3u) return (u8)(SPR_WEAPON_GLYPH_A + (u8)id);
    if (id == 4u) return SPR_WEAPON_GLYPH_B;
    if (id == 30u || id == 31u)
        return (u8)(SPR_WEAPON_GLYPH_B + 1u + (u8)(id - 30u));
    return 0;
}

// Moved from bank 5 (Antidote PR) to keep the pickup bank's emergency floor.
u8 pickup_spawn_weapon(u8 weapon_index, fix8_t x, fix8_t y) BANKED {
    u8 idx;
    if (weapon_index >= N_ITEMS || items[weapon_index].kind != ITEM_KIND_WEAPON)
        return 0xFF;
    idx = pickup_spawn(PICKUP_WEAPON, x, y);
    if (idx != 0xFF) {
        u8 glyph = weapon_glyph(weapon_index);
        entities[idx].ai_data[1]  = weapon_index;
        entities[idx].sprite_tile = glyph ? glyph : SPR_ITEM_WEAPON;
        // Red orb = weapon; the bank bit selects the per-weapon glyph.
        entities[idx].palette     = glyph ? (0x04 | SPR_WEAPON_GLYPH_BANK) : 0x04;
        entities[idx].state       = 45;        // grace: no instant pickup
    }
    return idx;
}

u8 pickup_spawn_farfold_relic(u8 item_index, fix8_t x, fix8_t y) BANKED {
    u8 idx = pickup_spawn(PICKUP_FARFOLD_RELIC, x, y);
    if (idx != 0xFF) {
        entities[idx].ai_data[1] = item_index;
        entities[idx].sprite_tile = pickup_item_sprite(item_index);
        entities[idx].palette = 0x06;
        entities[idx].hitbox = (u8)0x88;
        // Optional exploration cannot be a four-second reaction test. The
        // cache orb persists until claimed or the player leaves the district.
        entities[idx].state_timer = 0;
    }
    return idx;
}

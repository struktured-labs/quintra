#pragma bank 7

#include <gb/gb.h>

#include "core/types.h"
#include "game/entity.h"
#include "game/pickup.h"
#include "game/player.h"
#include "game/run_state.h"
#include "render/tiles.h"
#include "game/stat_curve.h"

// Procgen places counters; this module owns deterministic stock identity,
// payload, art, and prices.
static u8 market_weapon(void) {
    u8 count = pickup_weapon_count();
    u8 pick;
    if (count < 2) return player.starter_weapon;
    pick = pickup_weapon_from_roll((u8)(count - 2
        + (((u8)run_state.run_seed ^ run_state.bosses_beaten) & 1)));
    return (pick == player.starter_weapon) ? pickup_next_weapon(pick) : pick;
}

static u8 ware_owned(u8 ware) {
    u8 item = ware == WARE_PHOENIX ? ITEM_ID_PHOENIX_THREAD
        : ware == WARE_ECHO ? ITEM_ID_ECHO_PRISM
        : ware == WARE_RICOCHET ? ITEM_ID_RICOCHET_RUNE
        : ware == WARE_THORN ? ITEM_ID_THORN_CROWN
        : ware == WARE_DRUM ? ITEM_ID_WAR_DRUM
        : ware == WARE_FLASK ? ITEM_ID_MOON_FLASK
        : ware == WARE_BLAST ? ITEM_ID_BLAST_SEED
        : ware == WARE_BOOMERANG ? ITEM_ID_BOOMERANG
        : ware == WARE_HOOKSHOT ? ITEM_ID_HOOKSHOT
        : ware == WARE_MORNINGSTAR ? ITEM_ID_MORNINGSTAR
        : ware == WARE_BOMBS ? ITEM_ID_BOMBS : 0xFF;
    u8 i;
    if (item == 0xFF) return 0;
    // Key items are owned bits, not Pack slots (#302). Every id from the
    // Boomerang up is one; the shift lands its bit (0x10 << (id - 45)) on 1.
    if (item >= KEY_ITEM_FIRST)
        return (u8)(player.waygear_owned >> (u8)(item - (KEY_ITEM_FIRST - 4u))) & 1u;
    for (i = 0; i < INVENTORY_SLOTS; ++i)
        if (player.inventory[i] == item) return 1;
    return 0;
}

void pickup_configure_shop_ware(u8 idx, u8 ware) BANKED {
    if (ware == WARE_WEAPON) entities[idx].ai_data[3] = market_weapon();
    else if (ware == WARE_ITEM) {
        entities[idx].ai_data[3] = pickup_farfold_relic_for_class(
            (u8)((run_state.run_seed >> 8) ^ run_state.bosses_beaten));
    }
    switch (ware) {
        case WARE_HEART:   entities[idx].sprite_tile = SPR_HEART; break;
        case WARE_ITEM:
            entities[idx].sprite_tile = pickup_item_sprite(entities[idx].ai_data[3]);
            break;
        case WARE_BIG:     entities[idx].sprite_tile = SPR_ITEM_IRON_HEART; break;
        case WARE_FORGE:   entities[idx].sprite_tile = SPR_ITEM_POWER_STONE; break;
        case WARE_RUNE:    entities[idx].sprite_tile = SPR_ITEM_MANA_GEM; break;
        case WARE_SURGE:   entities[idx].sprite_tile = SPR_ITEM_SURGE; break;
        case WARE_VAMP:    entities[idx].sprite_tile = SPR_ITEM_BLOOD_SIGIL; break;
        case WARE_CHART:   entities[idx].sprite_tile = SPR_ITEM_CHART; break;
        case WARE_WEAPON:  entities[idx].sprite_tile = SPR_ITEM_WEAPON; break;
        case WARE_GLASS:   entities[idx].sprite_tile = SPR_ITEM_SWIFT_FANG; break;
        case WARE_PHOENIX: entities[idx].sprite_tile = SPR_ITEM_PHOENIX; break;
        case WARE_ASCEND:  entities[idx].sprite_tile = SPR_ITEM_ASCEND; break;
        case WARE_ECHO:    entities[idx].sprite_tile = SPR_ITEM_ECHO; break;
        case WARE_RICOCHET: entities[idx].sprite_tile = SPR_ITEM_RICOCHET; break;
        case WARE_THORN:   entities[idx].sprite_tile = SPR_ITEM_THORN; break;
        case WARE_DRUM:    entities[idx].sprite_tile = SPR_ITEM_DRUM; break;
        case WARE_FLASK:   entities[idx].sprite_tile = SPR_ITEM_FLASK; break;
        case WARE_BLAST:   entities[idx].sprite_tile = SPR_ITEM_BLAST_SEED; break;
        case WARE_BOOMERANG: entities[idx].sprite_tile = SPR_ITEM_BOOMERANG; break;
        case WARE_HOOKSHOT: entities[idx].sprite_tile = SPR_WAYGEAR_HOOK; break;
        case WARE_MORNINGSTAR: entities[idx].sprite_tile = SPR_ITEM_MORNINGSTAR; break;
        case WARE_BOMBS: entities[idx].sprite_tile = SPR_ITEM_BOMB_BAG; break;
        case WARE_ANTIDOTE: entities[idx].sprite_tile = SPR_ITEM_ANTIDOTE; break;
        default:           entities[idx].sprite_tile = SPR_ITEM_POWER_STONE; break;
    }
    entities[idx].palette = (ware == WARE_ITEM || ware == WARE_FORGE
            || ware == WARE_BIG
            || ware == WARE_PHOENIX || ware == WARE_DRUM) ? 0x05
        : (ware == WARE_SURGE || ware == WARE_RUNE
            || ware == WARE_CHART || ware == WARE_ASCEND
            || ware == WARE_ECHO || ware == WARE_RICOCHET
            || ware == WARE_FLASK || ware == WARE_BOOMERANG) ? 0x06
        : 0x04;
    if (ware==WARE_MORNINGSTAR) entities[idx].palette=SPR_MORNINGSTAR_PROP;
    if (ware==WARE_BOMBS) entities[idx].palette=SPR_BOMB_BAG_PROP;
    if (ware==WARE_ANTIDOTE) entities[idx].palette=ANTIDOTE_ICON_PROP; // green vial, bank 1
}

u8 pickup_dungeon_featured_ware(u8 shelf) BANKED {
    static const u8 build_wares[6] = {
        WARE_VAMP, WARE_WEAPON, WARE_GLASS, WARE_ECHO,
        WARE_RICOCHET, WARE_THORN,
    };
    static const u8 tactical_wares[10] = {
        WARE_SURGE, WARE_CHART, WARE_PHOENIX, WARE_ASCEND,
        WARE_DRUM, WARE_FLASK, WARE_BOOMERANG, WARE_HOOKSHOT,
        WARE_MORNINGSTAR, WARE_BOMBS,
    };
    u8 roll = (u8)((u8)run_state.run_seed ^ run_state.bosses_beaten);
    u8 pick, tries = 0;
    // Contiguous low-byte seeds enumerate every pair.
    // If a unique relic is already carried, walk forward within that shelf
    // so a later merchant never wastes its interesting counter on a dead
    // duplicate.
    if (shelf) {
        pick = (u8)((roll / 6) % 10);
        while (tries++ < 10 && ware_owned(tactical_wares[pick]))
            pick = (u8)((pick + 1) % 10);
        return tactical_wares[pick];
    }
    pick = (u8)(roll % 6);
    while (tries++ < 6 && ware_owned(build_wares[pick]))
        pick = (u8)((pick + 1) % 6);
    return build_wares[pick];
}

u8 pickup_dungeon_ware_price(u8 ware) BANKED {
    if (ware == WARE_CHART) return 15;
    if (ware == WARE_ASCEND) return 18;
    // Stat wares (#1268): their prices live with the curve.
    if (ware == WARE_GLASS) return PRICE_SHELF_GLASS;
    if (ware == WARE_VAMP) return PRICE_SHELF_VAMP;
    if (ware == WARE_SURGE
        || ware == WARE_FLASK) return 20;
    if (ware == WARE_DRUM || ware == WARE_RICOCHET) return 28;
    if (ware == WARE_BLAST) return 32;
    if (ware == WARE_BOOMERANG) return 30;
    if (ware == WARE_HOOKSHOT) return 35;
    if (ware == WARE_PHOENIX || ware == WARE_BIG
        || ware == WARE_THORN) return 35;
    return 30;
}

void shop_note_bought(u8 x) BANKED {
    if (RUN_ROOM_IS_TOWN(run_state.room_counter)) {
        if (run_state.world_return_screen == TOWN_MARKET) {
            u8 slot = (x < 64) ? 0 : (x < 96) ? 1 : (x < 128) ? 2 : 3;
            run_state.shop_bought |= (u8)(0x10u << slot);
        } else if (run_state.world_return_screen == TOWN_ARRIVAL) {
            run_state.shop_civic |= 1;
        } else {
            // Quarter: forge near x=40, vamp near x=88, rune near x=120.
            run_state.shop_civic |= (x < 64) ? 2 : (x < 104) ? 4 : 8;
        }
        return;
    }
    if (run_state_is_shop()) {
        u8 slot = (x < 56) ? 0 : (x < 80) ? 1
            : (x < 104) ? 2 : (x < 140) ? 3 : 0xFF;
        if (slot < 4) run_state.shop_bought |= (u8)(1u << slot);
    }
}

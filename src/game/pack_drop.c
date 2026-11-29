#pragma bank 26
// Dropping Pack items (#300). Kept out of pickup.c: bank 5 has no room.

#include <gb/gb.h>

#include "core/types.h"
#include "game/antidote.h"
#include "game/entity.h"
#include "game/pickup.h"
#include "game/player.h"
#include "game/projectile.h"
#include "game/room.h"
#include "render/hud.h"
#include "render/tiles.h"
#include "content.h"

// The Pack is its own screen, so a drop is queued there and placed when the
// room resumes, like a Pack tool's effect.
#define DROP_QUEUE 4
static u8 drop_queue[DROP_QUEUE];
static u8 drop_n;

u8 pack_item_icon(u8 id) BANKED {
    // Stat relics 20..29 and shop relics 33..38 are contiguous in both the
    // item ids and the OBJ sheet.
    if (id >= 20u && id <= 29u) return (u8)(SPR_ITEM_IRON_HEART + (u8)(id - 20u));
    if (id >= 33u && id <= 38u) return (u8)(SPR_ITEM_PHOENIX + (u8)(id - 33u));
    if (id >= 40u && id <= 42u) return (u8)(SPR_ITEM_RIFT_BOMB + (u8)(id - 40u));
    if (id == ITEM_ID_GLASS_FANG) return SPR_ITEM_SWIFT_FANG;
    if (id == ITEM_ID_BLAST_SEED) return SPR_ITEM_BLAST_SEED;
    if (id == ITEM_ID_RIFT_LENS) return SPR_ITEM_RIFT_LENS;
    return SPR_ITEM_POWER_STONE;
}

static u8 item_index_of(u8 id) {
    u8 k;
    for (k = 0; k < N_ITEMS; ++k)
        if ((u8)items[k].id == id) return k;
    return 0xFF;
}

static u8 lowered(u8 stat, u8 by, u8 floor) {
    return (stat > (u8)(floor + by)) ? (u8)(stat - by) : floor;
}

u8 pickup_pack_drop(u8 id) BANKED {
    u8 i, k;
    if (id == 0xFF || ITEM_IS_KEY(id) || drop_n >= DROP_QUEUE) return 0;
    for (i = 0; i < INVENTORY_SLOTS; ++i)
        if (player.inventory[i] == id) break;
    if (i == INVENTORY_SLOTS) return 0;
    player.inventory[i] = 0xFF;
    drop_queue[drop_n++] = id;
    // A relic's bonus leaves with it; picking it up again grants it afresh.
    k = item_index_of(id);
    if (k != 0xFF && items[k].kind != ITEM_KIND_CONSUMABLE) {
        const item_def_t *it = &items[k];
        for (i = 0; i < it->n_effects; ++i) {
            const effect_t *ef = &it->effects[i];
            if (ef->kind != EFFECT_STAT_BOOST) continue;
            switch (ef->d0) {
                case STAT_HP:  player.hp_max = lowered(player.hp_max, ef->d1, 2); break;
                case STAT_MP:  player.mp_max = lowered(player.mp_max, ef->d1, 0); break;
                case STAT_ATK: player.atk = lowered(player.atk, ef->d1, 1); break;
                case STAT_DEF: player.def = lowered(player.def, ef->d1, 0); break;
                case STAT_SPD: player.spd = lowered(player.spd, ef->d1, 1); break;
                case STAT_LCK: player.lck = lowered(player.lck, ef->d1, 0); break;
            }
        }
        if (player.hp > player.hp_max) player.hp = player.hp_max;
        if (player.mp > player.mp_max) player.mp = player.mp_max;
    } else if (id == ITEM_ID_GLASS_FANG) {
        pickup_glass_fang_pact(0);
    }
    projectile_sync_player_relics();
    return 1;
}

void pickup_drop_apply_pending(void) BANKED {
    // One tile ahead of the hero, fanned out so several drops do not stack.
    static const i8 ahead_x[4] = { 0, 16, 0, -16 };   // FACE_S, E, N, W
    static const i8 ahead_y[4] = { 16, 0, -16, 0 };
    u8 n;
    if (!drop_n) return;
    for (n = 0; n < drop_n; ++n) {
        u8 id = drop_queue[n];
        u8 k = item_index_of(id);
        u8 f = (u8)(player.facing & 3);
        fix8_t x = FIX8((i16)player.x + 4 + ahead_x[f] + (ahead_y[f] ? (i16)n * 10 : 0));
        fix8_t y = FIX8((i16)player.y + 4 + ahead_y[f] + (ahead_x[f] ? (i16)n * 10 : 0));
        u8 idx;
        if (id == ITEM_ID_ANTIDOTE) idx = antidote_spawn(x, y);
        else if (k != 0xFF) idx = pickup_spawn_item(k, x, y);
        else {
            idx = pickup_spawn(PICKUP_DROPPED, x, y);
            if (idx != 0xFF) {
                entities[idx].ai_data[1] = id;
                entities[idx].sprite_tile = pack_item_icon(id);
                entities[idx].palette = 0x06;   // rift violet: a pact or charm
            }
        }
        if (idx == 0xFF) {
            // No entity slot: the item goes back rather than vanishing.
            pickup_regrant(id);
            continue;
        }
        pickup_mark_persistent(idx);
    }
    drop_n = 0;
    room_refresh_player_appearance(0);
    hud_redraw_all();
}

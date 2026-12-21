#pragma bank 54

#include <gb/gb.h>
#include "core/rng.h"
#include "game/pickup.h"
#include "game/player.h"
#include "render/hud.h"

// A warp simulates gear already found on the way here. Draw without
// replacement so even the last stage leaves five Pack slots free.
static void warp_gear(u8 stage) {
    u8 tools[KEY_ITEM_COUNT] = {
        ITEM_ID_BOOMERANG, ITEM_ID_HOOKSHOT, ITEM_ID_MORNINGSTAR, ITEM_ID_BOMBS
    };
    u8 supplies[3] = { ITEM_ID_RIFT_BOMB, ITEM_ID_ECHO_CHIME, ITEM_ID_MIRROR_SHARD };
    u8 count = stage >= 7 ? 3 : stage >= 4 ? 2 : 1;
    u8 weapons = pickup_weapon_count();
    u8 i, j, weapon;

    // Roll from the same weapon table as an orb. Exclude the class starter
    // by substituting the last entry if the roll lands on the starter.
    if (weapons > 1) {
        weapon = pickup_weapon_from_roll(rng_range((u8)(weapons - 1)));
        if (weapon == player.starter_weapon)
            weapon = pickup_weapon_from_roll((u8)(weapons - 1));
        player.starter_weapon = weapon;
    }
    for (i = 0; i < count; ++i) {
        j = rng_range((u8)(KEY_ITEM_COUNT - i));
        pickup_regrant(tools[j]);
        if (!i) player.active_item = tools[j];
        tools[j] = tools[KEY_ITEM_COUNT - 1 - i];

        j = rng_range((u8)(3 - i));
        pickup_regrant(supplies[j]);
        supplies[j] = supplies[2 - i];
    }
    // Already equipped, so START still opens the main Pack (and Rift Index).
    player.waygear_equipped &= (u8)~(player.waygear_owned & 0xF0u);
}

// Match the deep-stage checkpoints' minimum attack, speed, heart and
// mastery curves. Roll real relic effects on top, using the campaign taper.
void apply_stage_warp_progression(u8 stage) BANKED {
    static const u8 xp[] = { 0, 40, 25, 170, 0 };
    u8 i, j, item;
    u8 atk = player.atk, spd = player.spd;
    for (i = 0; i < stage; ++i) {
        // Keep each draw unique, even if the taper removes Swift Fang.
        item = (u8)(pickup_map_stat_relic(rng_next_u8()) + 10u);
        for (j = 0; j < i;) {
            if (player.inventory[j++] == item) {
                item = item == 29 ? 21 : (u8)(item + 1);
                j = 0;
            }
        }
        pickup_regrant(item);
        if (i == 1 || i == 4 || i == 7)
            player.hp_max = (u8)(player.hp_max + 2 > HP_CAP ? HP_CAP : player.hp_max + 2);
        if (atk < 15) ++atk;
        if (i % 3 == 1 && spd < PLAYER_SPD_MAX) ++spd;
        if (player.atk < atk) player.atk = atk;
        if (player.spd < spd) player.spd = spd;
    }
    if (stage) warp_gear(stage);
    player.hp = player.hp_max;
    player.mp = player.mp_max;
    player.coins = (u16)(stage * 8u);
    // Cumulative XP 0, 120, 265, 410, then capped at 520.
    player.maxwill_level = stage >= 4 ? 4 : (stage >= 2 ? 3 : (u8)(stage + 1));
    player.maxwill_xp = xp[stage >= 4 ? 4 : stage];
}

#pragma bank 54

#include <gb/gb.h>
#include "core/rng.h"
#include "game/pickup.h"
#include "game/player.h"
#include "render/hud.h"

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
    player.hp = player.hp_max;
    player.mp = player.mp_max;
    player.coins = (u16)(stage * 8u);
    // Cumulative XP 0, 120, 265, 410, then capped at 520.
    player.maxwill_level = stage >= 4 ? 4 : (stage >= 2 ? 3 : (u8)(stage + 1));
    player.maxwill_xp = xp[stage >= 4 ? 4 : stage];
}

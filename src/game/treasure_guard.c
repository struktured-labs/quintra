#pragma bank 13

#include "game/enemy_ai.h"
#include "game/boss_flash.h"
#include "game/entity.h"
#include "game/player.h"
#include "game/pickup.h"
#include "game/run_state.h"
#include "game/boss_rush.h"
#include "game/room.h"
#include "content.h"
#include "core/rng.h"
#include "audio/sfx.h"
#include "render/hud.h"
#include "game/loop.h"

u8 pickup_boss_relic_for_class(void) BANKED {
    return pickup_farfold_relic_for_class(rng_range(3));
}

void pickup_boss_spoils(fix8_t x, fix8_t y) BANKED {
    boss_flash_off();      // #1738: the wreck keeps no white
    pickup_mark_persistent(pickup_spawn(PICKUP_HEART_HALF, x - FIX8(8), y));
    pickup_mark_persistent(pickup_spawn(PICKUP_HEART_HALF, x + FIX8(16), y));
    pickup_mark_persistent(pickup_spawn(PICKUP_COIN_5, x, y - FIX8(8)));
    pickup_mark_persistent(pickup_spawn(PICKUP_COIN_5, x, y + FIX8(16)));
    // Every colossus yields a class-attuned passive item: the run's
    // guaranteed power curve...
    pickup_mark_persistent(pickup_spawn_item(pickup_boss_relic_for_class(),
        x + FIX8(4), y + FIX8(4)));
    // No heart container in a run (#1276): max HP comes from secrets now
    // (docs/balance/heart-sources.md), so a Colossus no longer walks the
    // hero up to the cap by stage 5. A Boss Rush has no secrets, so it
    // keeps its per-Colossus heart (#207).
    if (rush_active)
        pickup_mark_persistent(pickup_spawn_item(ITEM_INDEX_IRON_HEART,
            x + FIX8(4), y - FIX8(16)));
}

u8 pickup_farfold_relic_for_class(u8 roll) BANKED {
    /* At most one ATK and at most one SPD relic per hero (Swift counts as
       both and is not used here). Wolfkin/Vespine start at SPD 6, so Speed
       Ring is not in their structured pool; Corvin likewise gets mobility
       only from the tapered 10-orb roll. */
    /* No Iron Heart (index 10) since #1276: max HP comes from secrets.
       Wolfkin and Sauran take Tough Skin (13) in its place. */
    static const u8 relics[5][3] = {
        {12,13,16}, {13,16,19}, {12,15,13}, {12,15,16}, {12,13,15}
    };
    const u8 *pool = relics[player.class_id < 5 ? player.class_id : 0];
    u8 step, best, room, best_room = 0;
    while (roll >= 3) roll -= 3;
    // From the roll, the relic with the most room left in its stat, in
    // eighths of the cap (#1268); ties keep the roll's order. A fresh hero
    // usually takes Ward Charm or Power Stone first, Iron Heart once its
    // max HP lags behind.
    best = pool[roll];
    for (step = 0; step < 3; ++step) {
        u8 item = pool[roll];
        room = pickup_relic_room(item);
        if (step == 0 || room > best_room) { best = item; best_room = room; }
        if (++roll >= 3) roll = 0;
    }
    return best;
}

u8 treasure_cache_guarded(void) BANKED {
    u8 i;
    for (i = 0; i < MAX_ENTITIES; ++i)
        // An unkillable Bubble is an avoid-only hazard, like the room-clear
        // sweep treats it (#226): it must not keep the relic refused forever.
        if ((entities[i].flags & EF_ACTIVE) && entities[i].type == ENT_ENEMY
            && !(entities[i].ai_data[0] == ENEMY_BUBBLE
                 && ENEMY_IS_CLEAR_HAZARD(&entities[i])))
            return 1;
    return 0;
}

// The relic stays put while its reliquary still has a living foe, including
// off-screen guards and WAVE/TRAP/HOLD refills. It used to ignore the hero
// with no word of why; now it buzzes and shows a red GUARD notice at most
// every 90 VBlanks (1.5 s, the HPFULL/SPDMAX cadence). The cue is paced from
// the touch path alone (ai_data[4] = VBlank stamp, 0 = never shown), so a
// cache room pays no extra per-frame cost: these 248x248 reliquaries already
// run at the edge of the frame budget with a dozen-plus guards awake.
u8 treasure_cache_refused(entity_t *e) BANKED {
    u8 now;
    if (!treasure_cache_guarded()) return 0;
    now = g_vbl_epoch;
    if (!now) now = 1;
    if (!e->ai_data[4] || (u8)(now - e->ai_data[4]) >= 90) {
        e->ai_data[4] = now;
        sfx_play(SFX_REFUSE);
        hud_show_cache_guarded();
    }
    return 1;
}

void treasure_cache_prepare(void) BANKED {
    u8 i, count = 0;
    for (i = 0; i < MAX_ENTITIES; ++i)
        if ((entities[i].flags & EF_ACTIVE) && entities[i].type == ENT_ENEMY) count++;
    for (i = 0; i < 4 && count < 4; ++i) {
        u8 x = (i & 1) ? 27 : 25;
        u8 y = (u8)(19 + i * 2);
        u8 idx;
        if (!room_tile_walkable(room_tile_at_px(x * 8, y * 8))
            || !room_tile_walkable(room_tile_at_px(x * 8 + 15, y * 8 + 15))) continue;
        idx = enemy_spawn(i & 1 ? ENEMY_ORC : ENEMY_BLUE_CRAWLER, x, y);
        if (idx == 0xFF) break;
        entities[idx].ai_data[1] = 60;
        count++;
    }
}

// The Crux room's prize (moved from crux_tick.c, whose bank sits at its
// floor): one Pack tool charge, as a mandatory puzzle pays, and one relic for
// the two fights. #1264: both stay until the hero leaves the room. Never the
// Iron Heart (#1276): a seed that would roll it gets Tough Skin.
void pickup_crux_rewards(u8 x, u8 y) BANKED {
    u8 relic = (u8)(10 + (u8)(run_state.run_seed >> 8) % 10);
    if (relic == ITEM_INDEX_IRON_HEART) relic = 13;
    pickup_mark_persistent(pickup_spawn_item(
        (u8)(22 + (u8)run_state.run_seed % 3), (i16)x, (i16)y));
    pickup_mark_persistent(pickup_spawn_item(relic, (i16)x, (i16)(y + 16)));
}

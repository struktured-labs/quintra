#pragma bank 11

#include <gb/gb.h>

#include "audio/sfx.h"
#include "audio/boss_voice.h"
#include "audio/floor_sfx.h"
#include "core/rng.h"
#include "core/types.h"
#include "game/fight_relief.h"
#include "game/enemy_ai.h"
#include "game/briar_crown.h"
#include "game/bogheart.h"
#include "game/entity.h"
#include "game/player.h"
#include "game/projectile.h"
#include "game/boss_projectile.h"
#include "game/harkstone.h"
#include "game/bullet_kit.h"
#include "game/golem_fuse.h"
#include "game/boss_phase.h"
#include "game/boss_rush.h"

#include "game/finale_acts.h"
#include "game/hydra_bar.h"
#include "game/boss_doom.h"
#include "game/unnamer_bar.h"
#include "game/room.h"
#include "game/run_state.h"
#include "render/hud.h"

void rush_stone_fan(i16 cx, i16 cy, u8 damage) BANKED;

static u8 volley_aim(i16 cx, i16 cy) {
    i8 sx = ((i16)player.x > cx) ? 1 : ((i16)player.x < cx) ? -1 : 0;
    i8 sy = ((i16)player.y > cy) ? 1 : ((i16)player.y < cy) ? -1 : 0;
    u8 d;
    for (d = 0; d < 8; ++d)
        if (dir8_dx[d] == sx && dir8_dy[d] == sy) return d;
    return 0;
}

static u8 volley_stage;
static u8 volley_split_dir;
static void volley_shot(i16 x, i16 y, u8 d, i8 speed, u8 damage) {
    // Rows 5, 6 and 7 (Duskharrow, the Golem, the Hydra) are unused: the bullet
    // kit's (#1766).
    static const u8 patterns[9][3] = {
        {0,5,3}, {1,4,1}, {5,0,3}, {3,1,3}, {1,2,3},
        {5,5,3}, {5,5,4}, {1,3,1}, {3,4,3}
    };
    u8 seed_dir = volley_stage & 7;
    u8 seed = (d == seed_dir && speed == 1)
        || (!RUN_IS_EASY() && boss_phase && d == volley_split_dir);
    u8 pattern = patterns[volley_stage][boss_phase];
    u8 slot;
    if (seed) pattern = boss_phase == 2 ? BOSS_SHOT_SPIRAL : BOSS_SHOT_SEED;
    slot = boss_projectile_spawn(x, y, d << 2, pattern, seed ? 2 : 0, damage);
    if (slot != 0xFF) entities[slot].state = speed;
}

void boss_volley_tick(entity_t *e) BANKED {
    u8 d, k;
    u8 damage = e->damage > 3 ? 3 : e->damage;
    u8 cadence;
    i16 cx = FIX8_TO_INT(e->x) + 12;
    i16 cy = FIX8_TO_INT(e->y) + 12;
    if (!damage) damage = 1;
    // #1575: Bogheart's own beat, spores and flood replace the Mire's lanes.
    if (e->ai_data[2] == 4 && BOG_LIVE()) return;
    volley_stage = e->ai_data[2];
    volley_split_dir = (u8)((e->ai_data[5] + volley_stage) & 7);
    if (finale_volley(e)) return;         // The Unnamer's, with its own shout
    boss_voice(volley_stage, BOSS_VOICE_ATTACK);
    if (volley_stage == 5) {              // #1766: Duskharrow's bullet kit
        e->ai_data[1] = kit_dusk_volley(e);
        return;
    }
    if (volley_stage == 6) {              // the Sun Golem's
        e->ai_data[1] = golem_volley(e);
        return;
    }
    if (volley_stage == 7) {              // and the Blood Hydra's
        e->ai_data[1] = hydra_volley(e);
        return;
    }
    // #1766: Harkstone's curtain, one a guard landing (harkstone.c re-arms).
    if (volley_stage == 0 && HK_LIVE() && !(rush_active && !RUN_IS_EASY())) {
        harkstone_curtain(e);
        e->ai_data[1] = 220;
        return;
    }

    // Only volley_shot() spawns below, so one entity sweep serves it all.
    boss_projectile_batch(1);
    switch (e->ai_data[2]) {
        case 1: // Briar Crown (#1467): thorns and petals, or a Pollen Storm
            cadence = briar_volley(e);
            break;
        case 3: // Spider: alternating cardinal/diagonal web.
            for (d = (u8)(e->ai_data[5] & 1); d < 8; d = (u8)(d + 2))
                volley_shot(cx, cy, d, 2, damage);
            cadence = 44;
            break;
        case 4: // Mire: six mixed-speed scatter lanes.
            for (k = 0; k < 6; ++k)
                volley_shot(cx, cy, (u8)rng_range(8),
                    (i8)(1 + rng_range(3)), damage);
            cadence = 34;
            break;
        case 8: // Void Lord: World Collapse, one announced safe pocket.
            if (!e->ai_data[4]) {
                e->ai_data[4] = 1;
                e->ai_data[5] = (player.x >= (ROOM_COLOSSUS_W_PX >> 1)) ? 1 : 0;
                e->ai_data[5] |= (u8)(rng_next_u8() & 2);
                cadence = 132;
                // #1585: once an act it is the Doom Strike.
                if (unnamer_bar_collapse(e, e->ai_data[5] & 3)) {
                    // Past the half-health cut below, which fired the blast
                    // 18 ticks early (#1766). The omen kills every bullet and
                    // the reel after it stops this clock: the ring goes up on
                    // the omen's last tick.
                    e->ai_data[1] = (u8)(boss_doom_left() - 2);
                    boss_projectile_batch(0);
                    return;
                }
            } else {
                static const u8 safe_x[4] = { 20,188,20,188 };
                static const u8 safe_y[4] = { 20,20,100,100 };
                i16 dx = (i16)player.x - safe_x[e->ai_data[5] & 3];
                i16 dy = (i16)player.y - safe_y[e->ai_data[5] & 3];
                u8 blast = (u8)(damage + 1);
                if (dx < 0) dx = -dx;
                if (dy < 0) dy = -dy;
                room_shake(3, 40);
                // The blast's ring, its gap on the hero (#1766).
                if (kit_ready()) {
                    kit_damage = unnamer_bullet();
                    kit_ring((u8)cx, (u8)cy, kit_aim((u8)cx, (u8)cy), 2, 16, KIT_BOLT);
                }
                if (unnamer_bar_owns_blast()) {
                    // The Doom Strike dealt it (or a broken Collapse).
                } else if (sfx_floor_strike_big(), (u16)(dx + dy) > 20 && !player.shield_timer) {
                    if (RUN_IS_EASY()) blast = 1;
                    blast = fight_colossus_soak(blast);   // #661
                    player.hp = player.hp > blast ? (u8)(player.hp - blast) : 0;
                    player.iframes = 60;
                    fight_hurt_feedback(blast, SFX_DEATH);   // #1645
                } else sfx_play(SFX_CLEAR);
                e->ai_data[4] = 0;
                // finale_acts.c's curtains before the next Collapse.
                cadence = 26;
            }
            break;
        case 0:
            if (rush_active && !RUN_IS_EASY()) {
                rush_stone_fan(cx, cy, damage);
                cadence = 220; // one fan per guard landing
                break;
            }
            if (!RUN_IS_EASY()) {
                if (!(e->ai_data[5] & 1)) {
                    d = volley_aim(cx, cy);
                    volley_shot(cx, cy, d, 3, damage);
                    volley_shot(cx, cy, (u8)((d + 7) & 7), 2, damage);
                    volley_shot(cx, cy, (u8)((d + 1) & 7), 2, damage);
                    cadence = 30;
                } else {
                    for (d = 0; d < 8; ++d) volley_shot(cx, cy, d, 2, damage);
                    cadence = 58;
                }
                break;
            }
            // Easy keeps the original predictable ring.
        default:
            for (d = 0; d < 8; ++d) volley_shot(cx, cy, d, 2, damage);
            volley_shot(cx, cy, volley_aim(cx, cy), 2, damage);
            cadence = 46;
            break;
    }
    boss_projectile_batch(0);

    if (e->ai_data[2] != 8) e->ai_data[5]++;
    // #1872: but in The Unnamer's full fight a Collapse's charge keeps its 132
    // ticks: 21 to see it, the rest to cross the arena to the corner.
    if (cadence > 34 && e->hp < (u8)(e->ai_data[6] >> 1)
        && !(cadence == 132 && e->ai_data[2] == 8 && unnamer_bullet() == UB_BULLET_FULL))
        cadence = (u8)(cadence - 18);
    e->ai_data[1] = cadence;
    if (e->ai_data[2] == 8 && e->ai_data[4] == 1) sfx_floor_wind_big(cadence);
}

#pragma bank 9

#include <gb/gb.h>

#include "audio/sfx.h"
#include "audio/boss_voice.h"
#include "core/rng.h"
#include "core/types.h"
#include "game/fight_relief.h"
#include "game/enemy_ai.h"
#include "game/entity.h"
#include "game/player.h"
#include "game/projectile.h"
#include "game/boss_projectile.h"
#include "game/room.h"
#include "game/run_state.h"
#include "render/hud.h"
#include "render/tiles.h"
#include "game/cinder_big.h"
#include "game/kiln.h"
#include "game/kiln_pack.h"
#include "game/boss_flash.h"
#include "game/boss_rush.h"

// Five independent 16x16 Kilnbacks (four sprites each, OAM 4..23) own the
// first act; they fuse into the Kiln King (#1480, kiln.c, bank 52), a BG-tile
// body. Generic entities use [cinder_oam_end, cinder_oam_limit). The eight
// delayed floor brands are 16x16 or 24x24 fire pools painted into the
// background (cinder_big.c, bank 18), so they cost no OAM at any size.
u8 cinder_pack_active;
u8 cinder_boss_index = 0xFF;
u8 cinder_damage_open;
u8 cinder_phase;
u8 cinder_pattern;
u8 cinder_breath_lanes;
u8 cinder_pack_alive;
u8 cinder_timer;
u8 cinder_pack_x[CINDER_KILNBACKS];
u8 cinder_pack_y[CINDER_KILNBACKS];

static u8 cinder_last_hp;
static u8 cinder_brand_variant;
// #1094: the peel's destination, fixed when the peel starts (timer 120).
static u8 cinder_peel_x;
static u8 cinder_peel_y;
static u8 cinder_clink_cool;
static u8 cinder_armor_flash;
u8 cinder_armor_sparks;
// Armor clinks that actually sounded (headless tests tell them from SFX_HIT).
u8 cinder_clink_count;
// Real damage (any HP drop) blinks the pack for 12 frames.
static u8 cinder_hurt_flash;

extern u8 entity_anim_counter;
extern u8 sfx_will_active;

static u8 cinder_abs_diff(u8 a, u8 b) {
    return a > b ? (u8)(a - b) : (u8)(b - a);
}

static u8 cinder_step_toward(u8 value, u8 target, u8 speed) {
    if (value < target) {
        u8 gap = (u8)(target - value);
        return (gap < speed) ? target : (u8)(value + speed);
    }
    if (value > target) {
        u8 gap = (u8)(value - target);
        return (gap < speed) ? target : (u8)(value - speed);
    }
    return value;
}

static void cinder_move_member(u8 i, u8 x, u8 y, u8 speed) {
    cinder_pack_x[i] = cinder_step_toward(cinder_pack_x[i], x, speed);
    cinder_pack_y[i] = cinder_step_toward(cinder_pack_y[i], y, speed);
}

static void cinder_hurt_player(u8 raw) {
    u8 taken;
    if (player.iframes || player.shield_timer) return;
    taken = fight_colossus_soak(raw);   // #661: the Normal pack costs 25% of its hits
    player.hp = (player.hp > taken) ? (u8)(player.hp - taken) : 0;
    // Easy is the deep-content inspection mode. Cinder's overlapping pack,
    // persistent brands, and ordinary bullet field all share this one damage
    // epoch, so give testers a full 2.5-second read without changing Normal's
    // authored 36-frame pressure or removing any pattern.
    player.iframes = RUN_IS_EASY() ? 150 : 36;
    if (fight_hurt_feedback(taken, SFX_HURT))   // #1645: 0 is a block
        room_shake(1, 8);
}

// The pack's brands are 16x16 pools. Fairness (Argon review): every pool
// warns for at least CINDER_POOL_WARN_P1 frames (the burn time is kept).
static void cinder_hazard_add(u8 x, u8 y, u8 delay, u8 ttl) {
    cinder_fire_add_fair(x, y, delay, ttl, 2, 0xFF, 0xFF);
}

static void cinder_hazards_tick(void) {
    if (cinder_fire_tick()) cinder_hurt_player(1);
}

// The pack and the fusing husks (the Kiln King owns its own contact).
static void cinder_body_contact(void) {
    u8 i, count;
    u8 px = (u8)(player.x + 8);
    u8 py = (u8)(player.y + 12);
    if (player.iframes || player.shield_timer) return;
    count = (cinder_phase == 0) ? cinder_pack_alive : CINDER_KILNBACKS;
    for (i = 0; i < count; ++i) {
        if (px >= (u8)(cinder_pack_x[i] + 1) && px < (u8)(cinder_pack_x[i] + 15)
            && py >= (u8)(cinder_pack_y[i] + 4) && py < (u8)(cinder_pack_y[i] + 18)) {
            // #1753: an attacking body hits twice as hard as its fire. One
            // still walking to its place (no tell yet), or standing by while
            // the vent is open (the close heroes' way in), does not.
            cinder_hurt_player(((u8)(cinder_timer - 36) >= 84
                || rush_active || RUN_IS_EASY()) ? 1 : 2);
            return;
        }
    }
}

static u8 cinder_shot_touches_body(const entity_t *shot) {
    u8 i, count;
    u8 x = (u8)(FIX8_TO_INT(shot->x) + 3);
    u8 y = (u8)(FIX8_TO_INT(shot->y) + 3);
    count = cinder_phase == 0 ? cinder_pack_alive : CINDER_KILNBACKS;
    for (i = 0; i < count; ++i)
        if (x >= cinder_pack_x[i] && x < (u8)(cinder_pack_x[i] + 16)
            && y >= cinder_pack_y[i] && y < (u8)(cinder_pack_y[i] + 16))
            return 1;
    return 0;
}

// Metallic ping, not SFX_HIT: a rejected shot must not sound like damage.
// Cooled so a Swarm or MAX volley stays a readable clink, not a noise wall.
static void cinder_armor_clink(void) {
    if (cinder_clink_cool) return;
    if (sfx_melody_locked() || sfx_will_active) return;
    sfx_claim_channels(8, 8);
    NR10_REG = 0x00;
    NR11_REG = 0x00;
    NR12_REG = 0xC1;
    NR13_REG = (u8)(2008 & 0xFF);
    NR14_REG = 0x80 | (u8)(2008 >> 8);
    NR42_REG = 0x91;
    NR43_REG = 0x14;
    NR44_REG = 0x80;
    cinder_clink_cool = 8;
    cinder_clink_count++;
}

static void cinder_armor_collision(entity_t *e) {
    u8 i;
    for (i = 0; i < MAX_ENTITIES; ++i) {
        if (!(entities[i].flags & EF_ACTIVE)
            || entities[i].type != ENT_PROJECTILE
            || !(entities[i].flags & EF_PLAYER_PROJ)) continue;
        // During recovery the logical anchor is the one exposed vent/head;
        // leave that overlap for combat_resolve so crits, relics, MAX attacks,
        // and pierce keep their ordinary semantics. Every other visible pixel
        // remains furnace armor and must spark instead of letting a shot pass
        // confusingly through one of the five bodies.
        if (cinder_damage_open && e->hitbox
            && aabb_overlap_ee(&entities[i], e)) continue;
        if (!cinder_shot_touches_body(&entities[i])) continue;
        // Palette 1 and a slightly longer spark, plus the clink, so this
        // reject is not mistaken for a damaging SFX_HIT crunch.
        fx_spawn(SPR_FX_IMPACT, 1,
            FIX8_TO_INT(entities[i].x), FIX8_TO_INT(entities[i].y), 8);
        entity_kill(i);
        cinder_armor_clink();
        if (cinder_armor_sparks < 255) cinder_armor_sparks++;
        cinder_armor_flash = 6;
    }
}

static void cinder_pack_anchor(entity_t *e) {
    u8 vulnerable = cinder_pack_alive ? (u8)(cinder_pack_alive - 1) : 0;
    e->x = FIX8(cinder_pack_x[vulnerable]);
    e->y = FIX8(cinder_pack_y[vulnerable]);
    e->hitbox = 0xFE;
}

// #1752: the loose formations take turns, one aimed shot every period.
static u8 fire_wait, fire_next;
static void cinder_pack_fire(u8 period, u8 damage) {
    if (!cinder_timer) fire_wait = period;
    if (fire_next >= cinder_pack_alive) fire_next = 0;
    if (--fire_wait) {
        if (fire_wait <= KP_TELL) kp_tell = (u8)(1 << fire_next);
        return;
    }
    fire_wait = period;
    kiln_pack_shoot(fire_next, damage);
    fire_next++;
}

// KP_CHAIN (#1753): one Kilnback after another, 14 frames apart, slides over
// the hero's column, rattles for 14 frames and dives down it.
static void cinder_chain_tick(u8 speed) {
    static u8 low;                       // bit i: it waits on the bottom edge
    u8 i, u = cinder_timer, bit = 1;
    for (i = 0; i < cinder_pack_alive; ++i) {
        if (speed == 3 && i == 4) break;         // Easy: the fifth sits out
        if (!u) {                                // the edge far from the hero
            low |= bit;
            if (player.y >= 60) low ^= bit;
        }
        if (u < 24) {
            kp_gx[i] = (u8)player.x;
            if (kp_gx[i] > KP_RIGHT) kp_gx[i] = KP_RIGHT;
        } else if (u < 38) {
            kp_tell |= bit;
            kp_gx[i] = cinder_pack_x[i];
            if (u == 24) sfx_play(SFX_TICK);
        }
        // It dives (from frame 38) to the edge it did not wait on.
        kp_gy[i] = ((low & bit) != 0) == (u < 38) ? KP_BOTTOM : KP_TOP;
        cinder_move_member(i, kp_gx[i], kp_gy[i], speed);
        if (u < 14) break;                       // the rest wait their turn
        u -= 14;
        bit <<= 1;
    }
}

// #1753: a hit takes at most 1/KP_HITS of one Kilnback's band of the bar.
u8 kiln_pack_dealt(u8 j, u8 dmg) BANKED {
    static u8 carry;
    u8 cut = 0, hits;
    if (cinder_phase || j != cinder_boss_index) return dmg;
    hits = (u8)((entities[j].ai_data[6] >> 2) / CINDER_KILNBACKS);
    if (!hits) hits = 1;
    carry += hits;
    hits = (rush_active || RUN_IS_EASY()) ? KP_HITS_EASY : KP_HITS;
    while (carry >= hits) { carry -= hits; ++cut; }
    if (!cut) boss_flash_start(j);       // the HP drop starts it otherwise
    return cut < dmg ? cut : dmg;
}

static void cinder_wheel_tick(u8 speed) {
    static const u8 ax[8] = { 96,160,184,160,96,32,16,32 };
    static const u8 ay[8] = { 20,28,56,96,108,96,56,28 };
    u8 i, step = (u8)(cinder_timer / 24);
    for (i = 0; i < cinder_pack_alive; ++i) {
        u8 a = (u8)((step + i) & 7);
        // The rear beast leapfrogs through the center instead of simply
        // rotating, breaking the familiar circle read on its second beat.
        if (i == (u8)(cinder_pack_alive - 1)
            && cinder_timer >= 52 && cinder_timer < 78)
            cinder_move_member(i, 104, 60, (u8)(speed + 1));
        else cinder_move_member(i, ax[a], ay[a], speed);
    }
}

static void cinder_press_tick(u8 damage) {
    u8 i;
    u8 y = cinder_timer < 112
        ? (u8)(16 + (((u16)cinder_timer * 3u) >> 2)) : 100;
    for (i = 0; i < cinder_pack_alive; ++i) {
        u8 x = (u8)(12 + i * 40);
        // One furnace vaults sideways across the apparent safe lane while the
        // rest keep the top-to-bottom press intact.
        if (i == (u8)(cinder_pack_alive >> 1)
            && cinder_timer >= 52 && cinder_timer < 92)
            x = (u8)(x + ((cinder_timer & 0x20) ? 20 : 232));
        // Odd crucibles ride one body height behind the line, so a formed
        // 16x16 press puts three bodies on a scanline (four while it
        // regroups) instead of the old five-body, ten-sprite phalanx.
        cinder_move_member(i, x, (i & 1) ? (u8)(y > 40 ? y - 16 : y + 16) : y, 2);
    }
    if (cinder_timer == 96) {
        for (i = 0; i < cinder_pack_alive; ++i)
            boss_projectile_vector((i16)cinder_pack_x[i] + 8,
                cinder_pack_y[i], 0, -2, damage, BOSS_SHOT_LANE, 0);
        boss_voice(2, BOSS_VOICE_ATTACK);
    }
}

static void cinder_brand_tick(void) {
    static const u8 nx[9] = { 24,104,184,24,104,184,24,104,184 };
    static const u8 ny[9] = { 24,24,24,64,64,64,104,104,104 };
    static const u8 paths[4][8] = {
        { 0,1,2,5,8,7,6,3 }, // squared spiral
        { 0,4,8,5,2,1,3,7 }, // unlock-glyph diagonal
        { 6,3,0,4,2,5,8,7 }, // hooked lightning
        { 2,4,6,7,3,0,1,5 }, // false finish, then cross
    };
    u8 i, beat = 18;
    u8 step = (u8)(cinder_timer / beat);
    u8 variant = RUN_IS_EASY() ? 0 : cinder_brand_variant;
    for (i = 0; i < cinder_pack_alive; ++i) {
        u8 node = paths[variant][(u8)((step + i) & 7)];
        cinder_move_member(i, nx[node], ny[node], 2);
    }
    if ((cinder_timer % beat) == 0) {
        u8 node = paths[variant][step & 7];
        cinder_hazard_add((u8)(nx[node] + 8), (u8)(ny[node] + 8),
            18, 80);
    }
}

static void cinder_broken_tick(void) {
    static const u8 split_x[5] = { 28,52,156,180,104 };
    static const u8 split_y[5] = { 28,92,28,92,60 };
    static const u8 cage_x[5]  = { 44,164,164,44,104 };
    static const u8 cage_y[5]  = { 28,28,96,96,60 };
    u8 i;
    if (cinder_timer < 36) {
        // It deliberately begins as a familiar Wheel restart.
        cinder_wheel_tick(2);
    } else if (cinder_timer < 76) {
        for (i = 0; i < cinder_pack_alive; ++i)
            cinder_move_member(i, split_x[i], split_y[i], 3);
    } else if (cinder_timer < 124) {
        // Two and three cross in opposing zigzags, like an irregular phone
        // unlock gesture rather than a second rotation.
        u8 flip = (u8)((cinder_timer >> 4) & 1);
        for (i = 0; i < cinder_pack_alive; ++i) {
            u8 x = ((i + flip) & 1) ? (u8)(172 - i * 9) : (u8)(24 + i * 9);
            u8 y = (u8)(24 + i * 19);
            cinder_move_member(i, x, y, 3);
        }
    } else {
        // The obvious center gap closes; the real exit is behind the final
        // furnace, whose rear vent is also the damage window.
        for (i = 0; i < cinder_pack_alive; ++i)
            cinder_move_member(i, cage_x[i], cage_y[i], 2);
    }
}

// Act I (#1480): the five Kilnbacks hold the top quarter of the HP; at 3/4
// the last one falls and they fuse into the Kiln King.
static void cinder_update_alive(entity_t *e) {
    u8 half = (u8)(e->ai_data[6] - (e->ai_data[6] >> 2));
    u8 span = (u8)(e->ai_data[6] - half);
    u8 step = (u8)(span / CINDER_KILNBACKS);
    u8 next;
    if (!step) step = 1;
    if (e->hp <= half) next = 0;
    else {
        u8 remaining = (u8)(e->hp - half);
        next = (u8)((remaining + step - 1) / step);
        if (next > CINDER_KILNBACKS) next = CINDER_KILNBACKS;
    }
    while (next < cinder_pack_alive) {
        u8 fallen = (u8)(cinder_pack_alive - 1);
        cinder_hazard_add((u8)(cinder_pack_x[fallen] + 8),
            (u8)(cinder_pack_y[fallen] + 8), 0, 40);
        // Guaranteed half-heart beside the fallen body, clear of its pool.
        cinder_drop_kill_heart(cinder_pack_x[fallen], cinder_pack_y[fallen]);
        cinder_pack_alive--;
        room_shake(1, 14);
        sfx_play(SFX_DEATH);
    }
}

static void cinder_pack_phase_tick(entity_t *e, u8 damage) {
    static const u8 fire_period[4] = { 28, 40, 32, 24 };
    cinder_update_alive(e);
    if (!cinder_pack_alive) {
        cinder_phase = 1;
        kp_tell = 0;
        cinder_timer = 0;
        cinder_damage_open = 0;
        e->hitbox = 0;
        room_shake(2, 28);
        boss_voice(2, BOSS_VOICE_PHASE);
        return;
    }

    // Normal keeps its brief 44-frame vent. Easy is the hands-on inspection
    // mode: the same formation and attacks play, but the peel becomes
    // targetable earlier so a tester can actually progress to later stages.
    cinder_damage_open = cinder_timer >= (RUN_IS_EASY() ? 80 : 140);
    // #1752: every loose formation fires aimed, wound-up shots in turn; a
    // drill (#1753) follows each one and fires none: its bodies are the attack.
    kp_tell = 0;
    if (cinder_pattern >= KP_WALL) {
        u8 i, speed = RUN_IS_EASY() ? 3 : 4;
        if (cinder_timer < 120) {
            if (cinder_pattern == KP_CHAIN) cinder_chain_tick(speed);
            else {
                kiln_pack_drill();
                for (i = 0; i < cinder_pack_alive; ++i)
                    cinder_move_member(i, kp_gx[i], kp_gy[i], speed);
            }
        }
    } else {
        u8 period = fire_period[cinder_pattern];
        switch (cinder_pattern) {
            case 0: cinder_wheel_tick(2); break;
            case 1: cinder_press_tick(damage); break;
            case 2: cinder_brand_tick(); break;
            default: cinder_broken_tick(); break;
        }
        cinder_pack_fire(period, damage);
    }
    // The final furnace peels away from the formation before its vent opens.
    // Anchor that tell to the champion's current camera neighborhood so a
    // wide-arena scroll can never place the only punish window off-screen.
    if (cinder_timer == 120) {
        // Primary weapons own cardinal lanes. The old 40x28 diagonal follow
        // point made the bright vent continuously evade those lanes unless a
        // player happened to pin it against an arena boundary. Alternate a
        // horizontal peel and a vertical peel by formation: positioning is
        // still required, but the announced recovery is genuinely hittable.
        // #1094: the spot is chosen once, from where the champion stands as
        // the peel starts. Recomputed every frame it kept the vent 40-48px
        // ahead of anyone walking in (it moves 4px/f), so a close-range
        // hero only reached it pinned against a wall (Wolfkin and Vespine
        // timed out 91 of 96 average-tier Normal fights).
        i16 target_x = player.x;
        i16 target_y = player.y;
        if (cinder_pattern & 1)
            target_y = player.y < 64
                ? (i16)player.y + 40 : (i16)player.y - 40;
        else
            target_x = player.x < 112
                ? (i16)player.x + 48 : (i16)player.x - 48;
        if (target_x < 8) target_x = 8;
        if (target_x > 200) target_x = 200;
        if (target_y < 16) target_y = 16;
        if (target_y > 108) target_y = 108;
        cinder_peel_x = (u8)target_x;
        cinder_peel_y = (u8)target_y;
    }
    if (cinder_timer >= 120)
        cinder_move_member((u8)(cinder_pack_alive - 1), cinder_peel_x, cinder_peel_y, 4);
    cinder_pack_anchor(e);
    e->state = cinder_pattern;
    // The open vent already blinks in cinder_draw; ai_data[7] is damage only.
    if (cinder_damage_open && (cinder_timer & 7) == 0) sfx_play(SFX_TICK);
    cinder_timer++;
    if (cinder_timer >= 184) {
        cinder_timer = 0;
        // Wheel, wall, Press, pincer, Brandwalk, chain, Broken.
        cinder_pattern = cinder_pattern < 3 ? (u8)(cinder_pattern + KP_WALL)
            : cinder_pattern == 3 ? 0 : (u8)(cinder_pattern - 3);
        cinder_damage_open = 0;
        boss_voice(2, BOSS_VOICE_ATTACK);
    }
}


static void cinder_transform_tick(entity_t *e) {
    u8 i;
    if (cinder_timer == 0) cinder_drop_phase_hearts();
    for (i = 0; i < CINDER_KILNBACKS; ++i)
        cinder_move_member(i, (u8)(80 + i * 8), 58, 2);
    if ((cinder_timer & 7) == 0) {
        cinder_hazard_add((u8)(96 + (cinder_timer & 31)), 66, 4, 24);
        room_shake(1, 5);
    }
    if (++cinder_timer >= 64) {
        // The husks have fused: the Kiln King stands up around them.
        cinder_phase = 2;
        cinder_pattern = 0;
        cinder_timer = 0;
        for (i = 4; i < 40; ++i) move_sprite(i, 0, 0);
        kiln_start(e);
        room_shake(3, 30);
        sfx_play(SFX_DEATH);
    }
}

void cinder_pack_reset(void) BANKED {
    static const u8 start_x[CINDER_KILNBACKS] = { 40,72,104,136,168 };
    static const u8 start_y[CINDER_KILNBACKS] = { 28,44,60,76,92 };
    u8 i;
    cinder_pack_active = 0;
    cinder_boss_index = 0xFF;
    for (i = 0; i < MAX_ENTITIES; ++i) {
        if ((entities[i].flags & EF_ACTIVE)
            && entities[i].type == ENT_ENEMY
            && entities[i].ai_data[0] == ENEMY_STONE_SENTINEL
            && (entities[i].ai_data[3] & 1)
            && entities[i].ai_data[2] == 2) {
            cinder_boss_index = i;
            break;
        }
    }
    if (cinder_boss_index == 0xFF) return;
    kiln_reset();          // a live stage-3 fight: no wreck from an earlier one
    // Easy keeps KILN_EASY_HP_PCT of the HP, as Harkstone does: at full HP
    // the mGBA Wolfkin pilot left the kiln at 71 of 158 after 7,800 frames.
    // The max is latched on the first tick (enemy_ai.c), so set both.
    if (RUN_IS_EASY() && !rush_active) {
        entity_t *b = &entities[cinder_boss_index];
        b->hp = (u8)((u16)b->hp * KILN_EASY_HP_PCT / 100u);
        if (b->ai_data[6]) b->ai_data[6] = b->hp;
    }
    for (i = 0; i < CINDER_KILNBACKS; ++i) {
        cinder_pack_x[i] = start_x[i];
        cinder_pack_y[i] = start_y[i];
    }
    cinder_fire_reset();
    cinder_phase = 0;
    cinder_pattern = 0;
    kp_tell = 0;
    cinder_pack_alive = CINDER_KILNBACKS;
    cinder_timer = 0;
    cinder_damage_open = 0;
    cinder_last_hp = entities[cinder_boss_index].hp;
    cinder_brand_variant = RUN_IS_EASY() ? 0 : (u8)(rng_next_u8() & 3);
    cinder_armor_sparks = 0;
    cinder_clink_cool = 0;
    cinder_armor_flash = 0;
    cinder_clink_count = 0;
    cinder_hurt_flash = 0;
    entities[cinder_boss_index].state = 0;
    entities[cinder_boss_index].state_timer = 0;
    entities[cinder_boss_index].vx = entities[cinder_boss_index].vy = 0;
    entities[cinder_boss_index].hitbox = 0xF8;
    cinder_pack_anchor(&entities[cinder_boss_index]);
    cinder_oam_end = (u8)(4 + 4 * CINDER_KILNBACKS);
    cinder_oam_limit = 40;
    cinder_pack_active = 1;
}

void cinder_pack_retire(void) BANKED {
    u8 oam;
    cinder_pack_active = 0;
    cinder_damage_open = 0;
    cinder_boss_index = 0xFF;
    kiln_off();
    cinder_fire_clear_all();
    cinder_oam_end = 4;
    cinder_oam_limit = 40;
    for (oam = 4; oam < 40; ++oam) move_sprite(oam, 0, 0);
}

void cinder_boss_tick(entity_t *e) BANKED {
    u8 damage = e->damage > 3 ? 3 : e->damage;
    if (!damage) damage = 1;
    if (!cinder_pack_active) return;
    if (e->hp < cinder_last_hp) cinder_hurt_flash = 12;
    cinder_last_hp = e->hp;
    cinder_hazards_tick();
    if (cinder_phase == 2) {
        // The Kiln King (kiln.c) owns its armour, contact and damage window.
        // It is BG tiles: the generic pass gets every OAM slot from 4.
        cinder_oam_end = 4;
        cinder_oam_limit = 40;
        kiln_tick(e, damage);
        return;
    }
    if (cinder_phase == 0) cinder_pack_phase_tick(e, damage);
    else cinder_transform_tick(e);
    if (cinder_clink_cool) cinder_clink_cool--;
    if (cinder_armor_flash) cinder_armor_flash--;
    cinder_body_contact();
    cinder_oam_end = (u8)(4 + 4 * (cinder_phase == 0
        ? cinder_pack_alive : CINDER_KILNBACKS));
    cinder_oam_limit = 40;
    // EF_ON_SCREEN is also combat's authoritative targetability bit. Keep the
    // logical anchor untargetable behind furnace brick, while this bank still
    // consumes colliding shots with a visible armor spark. The exposed vent
    // restores ordinary combat resolution and all champion/relic semantics.
    cinder_armor_collision(e);
    if (cinder_damage_open) e->flags |= EF_ON_SCREEN;
    else e->flags &= (u8)~EF_ON_SCREEN;
}

// Kilnback poses are 16x16 atlas quadrants: tiles t, t+1, t+4, t+5.
static u8 cinder_draw_member(u8 oam, u8 x, u8 y, u8 tile, u8 pal) {
    i16 sx = (i16)x - room_camera_x + 8;
    i16 sy = (i16)y - room_camera_y + 16;
    OAM_item_t *it = &shadow_OAM[oam];
    if (sx < -15 || sx >= ROOM_VIEW_W_PX + 8 || sy < -15 || sy >= ROOM_VIEW_H_PX + 16)
        return oam;
    it->y = (u8)sy; it->x = (u8)sx; it->tile = tile; it->prop = pal; ++it;
    it->y = (u8)sy; it->x = (u8)(sx + 8); it->tile = (u8)(tile + 1); it->prop = pal; ++it;
    it->y = (u8)(sy + 8); it->x = (u8)sx; it->tile = (u8)(tile + 4); it->prop = pal; ++it;
    it->y = (u8)(sy + 8); it->x = (u8)(sx + 8); it->tile = (u8)(tile + 5); it->prop = pal;
    return (u8)(oam + 4);
}

void cinder_draw(void) BANKED {
    entity_t *e;
    u8 i, oam = 4, pal, flash, hurt;
    if (!cinder_pack_active || cinder_boss_index >= MAX_ENTITIES) return;
    e = &entities[cinder_boss_index];
    if (!(e->flags & EF_ACTIVE)) {
        // Defeated: the Kiln King leaves its wreck in the arena.
        if (cinder_phase == 2) kiln_fall();
        cinder_pack_retire();
        return;
    }
    pal = e->palette;
    flash = e->ai_data[7] ? 1 : 0;
    if (flash) e->ai_data[7]--;
    // Ages in every phase, so a pack-phase hit never blinks the unfold.
    hurt = cinder_hurt_flash && (--cinder_hurt_flash & 2);

    if (cinder_phase == 2) return;   // the Kiln King is BG tiles
    {
        u8 count = cinder_phase == 0 ? cinder_pack_alive : CINDER_KILNBACKS;
        for (i = 0; i < count; ++i) {
            u8 tile;
            u8 member_pal = pal;
            u8 x = cinder_pack_x[i];
            if (cinder_phase == 1) tile = SPR_KILNBACK_HUSK;
            else if (cinder_damage_open && i == (u8)(cinder_pack_alive - 1)) {
                tile = SPR_KILNBACK_VENT;
                member_pal = (entity_anim_counter & 8) ? 0 : pal;
            } else tile = (entity_anim_counter & 8)
                ? SPR_KILNBACK_WALK_B : SPR_KILNBACK_WALK_A;
            // The wind-up: it rattles 1 px and glows, before a shot or a charge.
            if (kp_tell & (u8)(1 << i)) {
                x += (entity_anim_counter >> 1) & 1;
                if (entity_anim_counter & 4) member_pal = 3;
            }
            if (flash && i == (u8)(count - 1) && (e->ai_data[7] & 1))
                member_pal = 0;
            oam = cinder_draw_member(oam, x,
                cinder_pack_y[i], tile, member_pal);
        }
    }

    // Fire pools are background tiles now; only park unused pack slots.
    while (oam < cinder_oam_end) move_sprite(oam++, 0, 0);
}

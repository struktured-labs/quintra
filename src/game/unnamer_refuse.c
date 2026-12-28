#pragma bank 73   /* the 2 MiB cartridge's upper half */
// The Refusal (#1910). See unnamer_refuse.h.
#include <gb/gb.h>

#include "audio/boss_voice.h"
#include "audio/floor_sfx.h"
#include "audio/sfx.h"
#include "core/types.h"
#include "game/boss_doom.h"
#include "game/boss_overlay.h"
#include "game/boss_phase.h"
#include "game/boss_rush.h"
#include "game/boss_touch.h"
#include "game/bullet_kit.h"
#include "game/entity.h"
#include "game/finale_acts.h"
#include "game/player.h"
#include "game/room.h"
#include "game/run_state.h"
#include "game/rush_escalate.h"
#include "game/unnamer_bar.h"
#include "game/unnamer_refuse.h"
#include "generated/enemies.h"
#include "render/tiles.h"

u8 rf_state;                     // the rest lives in boss_overlay while it is set
extern u8 rf_bytes[BOV_REFUSE_BYTES];
#define rf_need  (rf_bytes[0])   // returns still to come
#define rf_miss  (rf_bytes[1])
#define rf_t     (rf_bytes[2])   // ticks in this state
#define rf_hp    (rf_bytes[3])   // his health, held
#define rf_orb   (rf_bytes[4])   // the orb's entity + 1
#define rf_speed (rf_bytes[5])   // its speed, 64ths of a pixel
#define rf_turn  (rf_bytes[6])   // the ring's turn
#define rf_clink (rf_bytes[7])
#define RF_SHARDS 6
#define rf_shard(k) (rf_bytes[(u8)(8 + (k))])   // its entity + 1

#define EASY RUN_IS_EASY()
#define SHARD_PAL (2 | 0x08)     // steel, VRAM bank 1
#define SHARD_TILE 40            // free in his arena
#define OWN_PAL 6
#define SHUT_PAL 2
#define SPEED_FIRST 64u          // 1 pixel a tick, then half again at each return
#define SPEED_STEP  32u

// His anchors (enemy_boss_motion.c): 1 is the upper middle.
static const u8 anchor_x[4] = { 40, 104, 160, 104 };
static const u8 anchor_y[4] = { 32, 32, 64, 40 };

static u8 far(u8 a, u8 b) { return a < b ? (u8)(b - a) : (u8)(a - b); }

// The larger of the two distances from the hero's middle.
static u8 hero_gap(u8 x, u8 y) {
    u8 dx = far(x, (u8)(player.x + 8)), dy = far(y, (u8)(player.y + 12));
    return dx > dy ? dx : dy;
}

// To an anchor: the upper middle, unless the hero is too near it.
static void stand(entity_t *e, u8 k) {
    if (hero_gap((u8)(anchor_x[k] + 12), (u8)(anchor_y[k] + 12)) < RF_NEAR)
        k = player.x < 104 ? 2 : 0;
    if ((e->state & 3) != k || (u8)e->x != anchor_x[k]) {
        fx_spawn(SPR_FX_IMPACT, 2, e->x + 12, e->y + 12, 10);
        e->state = k;
        e->x = FIX8(anchor_x[k]);
        e->y = FIX8(anchor_y[k]);
        boss_touch_landed(e);
        entity_refresh_visibility_of(e);
        fx_spawn(SPR_FX_IMPACT, 2, e->x + 12, e->y + 12, 12);
    }
}

void unnamer_refuse_reset(void) BANKED {
    rf_state = RF_NONE;
}

u8 unnamer_refuse_begin(entity_t *e) BANKED {
    u8 k;
    if (rf_state) e->palette = OWN_PAL;
    rf_state = RF_NONE;
    if (boss_act < 2 || run_state.bosses_beaten >= BOSSES_TO_WIN) return 0;
    rf_need = (u8)(boss_act - (EASY ? 1 : 0));        // 2 then 3; Easy 1, 2
    rf_miss = rf_t = rf_orb = rf_turn = rf_clink = 0;
    for (k = 0; k < RF_SHARDS; ++k) rf_shard(k) = 0;
    rf_hp = e->hp;
    rf_state = RF_WAIT;
    return 1;
}

// Two shards for each return still to come, circling him: his ring, read at a
// glance. Each is an effect sprite kept alive and moved from here.
static const u8 shard_art[16] = {
    0x00, 0x18, 0x18, 0x2C, 0x18, 0x2C, 0x3C, 0x4E,
    0x3C, 0x46, 0x18, 0x24, 0x18, 0x24, 0x00, 0x18
};
static const i8 turn48[48] = {       // 27 px round
    0, 4, 7, 10, 13, 16, 19, 21, 23, 25, 26, 27,
    27, 27, 26, 25, 23, 21, 19, 16, 13, 10, 7, 4,
    0, -4, -7, -10, -13, -16, -19, -21, -23, -25, -26, -27,
    -27, -27, -26, -25, -23, -21, -19, -16, -14, -10, -7, -4,
};

static u8 is_shard(u8 k) {
    const entity_t *s = &entities[(u8)(rf_shard(k) - 1)];
    return rf_shard(k) && s->type == ENT_FX && s->sprite_tile == SHARD_TILE;
}

static void ring(const entity_t *e) {
    u8 k, n = (u8)(rf_need << 1), a, step = rf_need == 3 ? 8 : rf_need == 2 ? 12 : 24;
    i16 x, y;
    entity_t *s;
    if (++rf_turn >= 96) rf_turn = 0;
    a = rf_turn >> 1;
    for (k = 0; k < RF_SHARDS; ++k) {
        if (k >= n) {                        // broken off by a return
            if (is_shard(k)) {
                s = &entities[(u8)(rf_shard(k) - 1)];
                fx_spawn(SPR_FX_IMPACT, 2, s->x, s->y, 14);
                entity_kill((u8)(rf_shard(k) - 1));
            }
            rf_shard(k) = 0;
            continue;
        }
        x = turn48[a];
        y = turn48[(u8)(a + 12) >= 48 ? (u8)(a - 36) : (u8)(a + 12)];
        if (rf_state == RF_GATHER) {         // they close in from twice as far
            x += (i16)(x * (i16)(RF_GATHER_TICKS - rf_t)) / RF_GATHER_TICKS;
            y += (i16)(y * (i16)(RF_GATHER_TICKS - rf_t)) / RF_GATHER_TICKS;
        }
        x += e->x + 12;
        y += e->y + 12;
        if (is_shard(k)) {
            s = &entities[(u8)(rf_shard(k) - 1)];
            s->x = FIX8(x);
            s->y = FIX8(y);
            s->state_timer = 8;
        } else rf_shard(k) = (u8)(fx_spawn(SHARD_TILE, SHARD_PAL, x, y, 8) + 1);
        a += step;
        if (a >= 48) a -= 48;
    }
}

// The orb at the hero, in 8.8 as the kit moves it: rf_speed along the longer
// side, so a slant is a little faster.
static void aim_orb(entity_t *o) {
    i16 dx = (i16)player.x + 8 - ((i16)(u8)o->x + 8);
    i16 dy = (i16)player.y + 12 - ((i16)(u8)o->y + 8);
    u8 ax = dx < 0 ? (u8)-dx : (u8)dx, ay = dy < 0 ? (u8)-dy : (u8)dy;
    u8 m = ax > ay ? ax : ay;
    u8 *p = (u8 *)o;
    u16 v;
    if (m < 28) return;                      // its course is set by now
    v = (u16)((u16)rf_speed * ax / m) << 2;
    if (dx < 0) v = (u16)(0u - v);
    p[5] = (u8)v; p[10] = (u8)(v >> 8);
    v = (u16)((u16)rf_speed * ay / m) << 2;
    if (dy < 0) v = (u16)(0u - v);
    p[9] = (u8)v; p[11] = (u8)(v >> 8);
}

static void throw_orb(entity_t *e) {
    u8 i, x = (u8)(e->x + 12), y = (u8)(e->y + 12);
    entity_t *o;
    if (!kit_ready()) return;
    kit_damage = 1;
    kit_shot(x, y, kit_aim(x, y), KIT_PEARL);
    for (i = 0, o = entities; i < MAX_ENTITIES; ++i, ++o)
        if (o->type == ENT_PROJECTILE && o->ai_data[6] == KIT_MARKER
            && o->state == KIT_PEARL && !(o->flags & EF_PLAYER_PROJ)) {
            rf_orb = (u8)(i + 1);
            aim_orb(o);
            rf_state = RF_ORB;
            rf_t = 0;
            sfx_play(SFX_FIRE);
            return;
        }
}

static void break_ring(entity_t *e, u8 reel) {
    u8 k;
    static const i8 dx[4] = { -20, 20, 0, 0 }, dy[4] = { 0, 0, -20, 20 };
    for (k = 0; k < RF_SHARDS; ++k)
        if (is_shard(k)) entity_kill((u8)(rf_shard(k) - 1));
    rf_state = RF_DONE;
    e->palette = OWN_PAL;
    e->hp = rf_hp;
    e->x_pad = reel;                         // no jump, no volley: open
    e->ai_data[7] = 16;
    for (k = 0; k < 4; ++k)
        fx_spawn(SPR_FX_IMPACT, 5, e->x + 12 + dx[k], e->y + 12 + dy[k], 16);
    room_shake(2, 20);
    sfx_play(SFX_WEAK);
    boss_voice(8, BOSS_VOICE_PAIN);
}

static void tell(entity_t *e) {
    rf_state = RF_TELL;
    rf_t = 0;
    rf_orb = 0;
    stand(e, 1);
    sfx_play(SFX_TICK);
}

u8 unnamer_batted(entity_t *e) BANKED {
    if (rf_state != RF_ORB) return 0;
    if (--rf_need) {
        // Sent back at once, faster: the tick below throws it.
        rf_speed += SPEED_STEP;
        rf_orb = 0;
        return 1;
    }
    break_ring(e, RF_REEL_TICKS);
    return 0;
}

u8 unnamer_shut(u8 j) BANKED {
    const entity_t *e = &entities[j];
    return rf_state >= RF_GATHER && rf_state != RF_DONE
        && e->ai_data[0] == ENEMY_STONE_SENTINEL && (e->ai_data[3] & 1)
        && e->ai_data[2] == 8;
}

u8 unnamer_reject(u8 i, u8 j) BANKED {
    entity_t *s = &entities[i];
    if (!unnamer_shut(j) || s->ai_data[6] == KIT_BATTED) return 0;
    if (!rf_clink) {
        rf_clink = 8;
        sfx_play(SFX_BLOCK);
        fx_spawn(SPR_FX_IMPACT, 0, s->x, s->y, 5);
    }
    s->flags &= (u8)~(EF_ACTIVE | EF_ALIVE);
    s->type = ENT_NONE;
    return 1;
}

u8 unnamer_refuse_tick(entity_t *e) BANKED {
    entity_t *o;
    u8 i;
    if (!rf_state) return 0;
    if (rf_state == RF_DONE) {               // whoever broke it, bat or time
        rf_state = RF_NONE;
        return 2;
    }
    if (rf_state == RF_WAIT) {
        if (rush_active && rush_ward_slot1) return 0;    // the rally first
        rf_state = RF_GATHER;
        rf_t = 0;
        rf_hp = e->hp;
        finale_quiet();
        boss_doom_cancel_now();              // an omen the act cut short
        e->ai_data[4] = 0;                   // nor a Collapse half charged:
        e->ai_data[1] = 60;                  // its blast came unannounced after
        sfx_floor_stop();                    // and its wind-up climbs no more
        // His crawlers leave too: one on the way home ate a good return.
        for (i = 0, o = entities; i < MAX_ENTITIES; ++i, ++o)
            if (o->type == ENT_ENEMY && o != e && (o->flags & EF_ACTIVE)) {
                fx_spawn(SPR_FX_IMPACT, 1, o->x, o->y, 10);
                entity_kill(i);
            }
        VBK_REG = 1;
        set_sprite_data(SHARD_TILE, 1, shard_art);
        VBK_REG = 0;
        e->palette = SHUT_PAL;
        stand(e, 1);
        boss_voice(8, BOSS_VOICE_PHASE);
    }
    e->x_pad = 2;                            // boss_phase.c: he only stands
    e->hp = rf_hp;                           // whatever else reaches him
    if (rf_clink) --rf_clink;
    ring(e);
    ++rf_t;
    switch (rf_state) {
    case RF_GATHER:
        // A rally that came due in this same moment goes first.
        if (rush_active && rush_ward_slot1) {
            rf_state = RF_WAIT;
            e->palette = OWN_PAL;
            return 0;
        }
        if (rf_t < RF_GATHER_TICKS) return 1;
        rf_speed = SPEED_FIRST;
        tell(e);
        return 1;
    case RF_TELL:
        if (!(rf_t & 7))
            fx_spawn(SPR_FX_IMPACT, 5, e->x + 12, e->y + 20, 6);
        if (rf_t >= RF_TELL_TICKS) throw_orb(e);
        return 1;
    }
    // RF_ORB
    if (!rf_orb) {                           // he has just sent it back
        if (rf_t < 6) return 1;
        if (hero_gap((u8)(e->x + 12), (u8)(e->y + 12)) < RF_NEAR) stand(e, 1);
        throw_orb(e);
        return 1;
    }
    o = &entities[(u8)(rf_orb - 1)];
    if (o->type == ENT_PROJECTILE && (o->flags & EF_ACTIVE)) {
        if (o->ai_data[6] == KIT_BATTED) { rf_t = 0; return 1; }
        if (o->ai_data[6] == KIT_MARKER && o->state == KIT_PEARL) {
            if (!(rf_t & 3)) aim_orb(o);
            return 1;
        }
    }
    // It hit the hero, was blocked or flew past.
    if (++rf_miss >= RF_GIVES_UP) {
        break_ring(e, 90);
        return 1;
    }
    if (rf_miss >= RF_MISSES) rf_need = 1;
    rf_speed = SPEED_FIRST;
    tell(e);
    return 1;
}

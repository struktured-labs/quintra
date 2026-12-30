#pragma bank 68   /* roomy; banks 1-63 are full or nearly so */
// Mini-bosses that cannot be cheesed (#1928). See miniboss_net.h.
#include <gb/gb.h>

#include "audio/sfx.h"
#include "core/types.h"
#include "game/enemy_ai.h"
#include "game/boss_doom.h"
#include "game/enemy_grid.h"
#include "game/golem_huge.h"
#include "game/briar_crown.h"
#include "game/entity.h"
#include "game/late_miniboss.h"
#include "game/magic.h"
#include "game/miniboss_net.h"
#include "game/player.h"
#include "game/procgen.h"
#include "game/projectile.h"
#include "game/room.h"
#include "game/run_state.h"
#include "game/status.h"
#include "game/sun_golem.h"
#include "game/trap_magma.h"
#include "render/tiles.h"

BANKREF(miniboss_chase)

// ---------------------------------------------------------------- the walk

// A blocked body used to slide sideways and turn back as soon as the slide made
// the other axis the farther one, into the same spot: it shuttled a pixel or two
// behind any wall wider than itself. Now it keeps one hand on the wall, whatever
// way that leads, until it is nearer the hero than where it was stopped
// and the way it was going is open. A hero who moves off starts it afresh.
//
// entity.state: the heading (0 up, 1 right, 2 down, 3 left), which hand is on the
// wall, and whether it is going round one. entity.vy: half its distance to
// the hero where it was stopped (vx is miniboss_anim.c's).
#define W_HEAD   0x03
#define W_RIGHT  0x04        // the right hand
#define W_ROUND  0x08
#define W_VERT   0x10        // it was stopped going up or down

static u8 goal_x, goal_y;    // where the hero stood when it was stopped

static const i8 head_x[4] = { 0, 1, 0, -1 };
static const i8 head_y[4] = { -1, 0, 1, 0 };

static u8 step(entity_t *e, u8 head) {
    head &= W_HEAD;
    return enemy_try_step(e, head_x[head], head_y[head]);
}

void miniboss_chase(entity_t *e) BANKED {
    i16 dx, dy;
    u8 ax, ay, dist, want, other, turn, head;
    if (++e->state_timer < 3) return;
    e->state_timer = 0;
    dx = (i16)player.x - FIX8_TO_INT(e->x);
    dy = (i16)player.y - FIX8_TO_INT(e->y);
    ax = (u8)(dx < 0 ? -dx : dx);
    ay = (u8)(dy < 0 ? -dy : dy);
    dist = (u8)((ax >> 1) + (ay >> 1));
    want = dx < 0 ? 3u : 1u;                 // the farther axis first
    other = dy < 0 ? 0u : 2u;
    if (ax < ay) { turn = want; want = other; other = turn; }
    // The way round was for a hero who stood there.
    if ((u8)((u8)player.x - goal_x + 12u) > 24u || (u8)((u8)player.y - goal_y + 12u) > 24u)
        e->state = 0;
    if (!(e->state & W_ROUND)) {
        goal_x = (u8)player.x;
        goal_y = (u8)player.y;
        if (!(ax | ay) || step(e, want)) return;
        // Met something: along it, the hero's way.
        e->vy = (i8)dist;
        e->state = (u8)(other | W_ROUND | (want == ((other + 1u) & 3u) ? W_RIGHT : 0)
            | (want & 1u ? 0 : W_VERT));
    } else {
        // The way it was going, and well past what stopped it.
        if ((want & 1u) == ((e->state & W_VERT) ? 1u : 0u)) want = other;
        if ((u8)(dist + 2u) < (u8)e->vy && step(e, want)) {
            e->state = 0;
            return;
        }
    }
    head = e->state & W_HEAD;
    turn = (e->state & W_RIGHT) ? 1u : 3u;   // toward the wall it has a hand on
    if (step(e, (u8)(head + turn))) head += turn;
    else if (step(e, head)) return;
    else if (step(e, (u8)(head - turn))) head -= turn;
    else if (step(e, (u8)(head + 2u))) head += 2u;
    e->state = (u8)((e->state & (u8)~W_HEAD) | (head & W_HEAD));
}

// ------------------------------------------------------------- the two nets

static u8 net_room;              // magic_room_serial they are for
static u8 net_x, net_y;          // where it last came nearer
u8 miniboss_net_t;                 // ticks since
static u8 net_hp, net_hurt;      // its health, and ticks since that fell
u8 miniboss_warp_t;              // the warp's warning (tests read these)
u8 miniboss_warp_x, miniboss_warp_y;
static u8 net_clock;             // entity_anim_counter at its last update
static u16 net_rest;             // ticks until another warp may come
static u8 camp_x, camp_y;        // the hero's spot
static u16 camp_t;               // and their time on it, of CAMP_T
u8 miniboss_lob_t;               // the lob's warning
u8 miniboss_lob_x, miniboss_lob_y;   // the middle of its ring

#define EASY RUN_IS_EASY()

static u8 apart(u8 a, u8 b) { return a > b ? (u8)(a - b) : (u8)(b - a); }

// Half the way from (x, y) to the hero.
static u8 way(u8 x, u8 y) {
    return (u8)((apart(x, (u8)player.x) >> 1) + (apart(y, (u8)player.y) >> 1));
}

// Own pixel work in OBJ palette 5, the coins', the same in every room: 1 amber,
// 2 brown, 3 pale yellow. The dark edge holds on every floor.
static const u8 net_art[64] = {
    // NET_TILE_MARK: the warp's mark
    0x00, 0x18, 0x18, 0x3C, 0x3C, 0x7E, 0x7E, 0xFF, 0x7E, 0xFF, 0x3C, 0x7E, 0x18, 0x3C, 0x00, 0x18,
    // NET_TILE_BALL
    0x00, 0x3C, 0x3C, 0x42, 0x7E, 0xB1, 0x7E, 0xA1, 0x7E, 0x81, 0x7E, 0x81, 0x3C, 0x42, 0x00, 0x3C,
    // NET_TILE_SHADOW
    0x00, 0x00, 0x3C, 0x3C, 0x42, 0x7E, 0x81, 0xFF, 0x81, 0xFF, 0x42, 0x7E, 0x3C, 0x3C, 0x00, 0x00,
    // NET_TILE_AIM: the lob's mark
    0x00, 0x18, 0x18, 0x24, 0x3C, 0x42, 0x7E, 0x99, 0x7E, 0x99, 0x3C, 0x42, 0x18, 0x24, 0x00, 0x18,
};

// At the start of every cue, a tile at a time: nothing keeps these four for us.
static void art(void) {
    u8 i;
    for (i = 0; i < 4; ++i) {
        CRITICAL {
            VBK_REG = 1;
            set_sprite_data((u8)(NET_TILE_MARK + i), 1, net_art + (u8)(i << 4));
            VBK_REG = 0;
        }
    }
}

// A ring that stands still: four marks, `r` from the middle.
static void ring(u8 x, u8 y, u8 r, u8 tile) {
    fx_spawn(tile, NET_PAL, (i16)x - 4 - r, (i16)y - 4, 9);
    fx_spawn(tile, NET_PAL, (i16)x - 4 + r, (i16)y - 4, 9);
    fx_spawn(tile, NET_PAL, (i16)x - 4, (i16)y - 4 - r, 9);
    fx_spawn(tile, NET_PAL, (i16)x - 4, (i16)y - 4 + r, 9);
}

// The body's 16 px box at (x, y): floor under all of it, no pit or magma, away
// from the room's edge (so never in a doorway), and in view.
static u8 lands(const entity_t *e, i16 x, i16 y) {
    if (x < 24 || y < 24 || x > (i16)room_world_width - 40 || y > (i16)room_world_height - 40)
        return 0;
    if (x < (i16)room_camera_x + 4 || x > (i16)room_camera_x + ROOM_VIEW_W_PX - 20
        || y < (i16)room_camera_y + 4 || y > (i16)room_camera_y + ROOM_VIEW_H_PX - 20) return 0;
    if (!enemy_grid_clear((u8)x, (u8)y, 14, 14) || !room_player_position_clear(x, y)) return 0;
    return !trap_monster_step_blocked(e, x, y);
}

// A flank of the hero, or the way they would run: beside them or behind, seen
// from the body, with nothing between it and them. 1 and the spot, or 0.
// 1: a 14x14 body fits at every 8 px on the line from (x, y) to the hero
// (hx, hy), up to the last 16 px, where the hero stands.
static u8 way_clear(i16 x, i16 y, i16 hx, i16 hy) {
    i16 dx = hx - x, dy = hy - y;
    i16 ax = dx < 0 ? -dx : dx, ay = dy < 0 ? -dy : dy;
    i16 m = ax > ay ? ax : ay;                           // the far spots are 33..62 px
    u8 n, k;
    if (m <= 16) return 1;
    n = (u8)((m - 16) >> 3);
    for (k = 1; k <= n; ++k) {
        i16 px = x + (i16)(dx * (i16)k) / (i16)(n + 2);
        i16 py = y + (i16)(dy * (i16)k) / (i16)(n + 2);
        if (!enemy_grid_clear((u8)px, (u8)py, 14, 14)) return 0;
    }
    return 1;
}

static u8 pick(const entity_t *e) {
    static const i8 round[5] = { 2, -2, 0, 1, -1 };     // eighths off "behind"
    static const u8 far[3] = { 52, 62, 44 };
    i16 hx = (i16)player.x, hy = (i16)player.y;
    i16 dx = hx - FIX8_TO_INT(e->x), dy = hy - FIX8_TO_INT(e->y);
    u8 behind, k, n, d;
    i16 ax = dx < 0 ? -dx : dx, ay = dy < 0 ? -dy : dy;
    behind = ax > (i16)(ay << 1) ? (dx < 0 ? 6u : 2u) : ay > (i16)(ax << 1) ? (dy < 0 ? 0u : 4u)
        : dx < 0 ? (dy < 0 ? 7u : 5u) : (dy < 0 ? 1u : 3u);
    for (k = 0; k < 15; ++k) {
        i16 x, y;
        n = k;
        for (d = 0; n >= 5; n -= 5) ++d;
        // The two flanks take turns.
        n = (n < 2 && (entity_anim_counter & 1)) ? (u8)(n ^ 1u) : n;
        n = (u8)((u8)(behind + round[n]) & 7u);
        d = far[d];
        if (n & 1u) d -= d >> 2;
        x = hx + (i16)dir8_dx[n] * d;
        y = hy + (i16)dir8_dy[n] * d;
        if (!lands(e, x, y)) continue;
        // It must be able to come from there: a straight, body-wide way to
        // the hero. Only the middle was looked at before, and a warp across a
        // wall left the body in a pocket the hero could not reach (#1986).
        if (!way_clear(x, y, hx, hy)) continue;
        if (apart((u8)x, (u8)FIX8_TO_INT(e->x)) < 32 && apart((u8)y, (u8)FIX8_TO_INT(e->y)) < 32)
            continue;
        miniboss_warp_x = (u8)x;
        miniboss_warp_y = (u8)y;
        return 1;
    }
    return 0;
}

static void nowhere(const entity_t *e) {        // it got somewhere: start again
    net_x = (u8)FIX8_TO_INT(e->x);
    net_y = (u8)FIX8_TO_INT(e->y);
    miniboss_net_t = 0;
}

static u8 warp_tick(entity_t *e) {
    --miniboss_warp_t;
    e->ai_data[7] = (miniboss_warp_t & 4) ? 2 : 0;       // it blinks where it stands
    if (miniboss_warp_t && (miniboss_warp_t & 7) == ((NET_WARN - 1) & 7))
        ring(miniboss_warp_x + 8, miniboss_warp_y + 8, 12, NET_TILE_MARK);
    if (miniboss_warp_t) return 1;
    net_rest = NET_REST;
    nowhere(e);
    // The hero walked onto the mark: it stays, and may try again before long.
    if (apart(miniboss_warp_x, (u8)player.x) < NET_CLEAR
        && apart(miniboss_warp_y, (u8)player.y) < NET_CLEAR) {
        net_rest = NET_RETRY;
        return 0;
    }
    fx_spawn(SPR_FX_IMPACT, 2, FIX8_TO_INT(e->x) + 4, FIX8_TO_INT(e->y) + 4, 12);
    e->x = FIX8(miniboss_warp_x);
    e->y = FIX8(miniboss_warp_y);
    e->state = 0;
    nowhere(e);
    entity_refresh_visibility_of(e);
    if (e->ai_data[1] < NET_GRACE) e->ai_data[1] = NET_GRACE;   // no shot on arrival
    fx_spawn(SPR_FX_IMPACT, 2, (i16)miniboss_warp_x + 4, (i16)miniboss_warp_y + 4, 12);
    sfx_play(SFX_HIT);
    return 1;
}

static void lob_tick(entity_t *e) {
    u8 slot, fly = LOB_FLY;
    if (--miniboss_lob_t == 0) {
        // It lands as an ordinary hit: a ward, armour and i-frames all count.
        // A Colossus's own damage is its body's: the area strike's 2 is the
        // size of a hit on a spot (#1996).
        slot = ((e->ai_data[3] & 1) && BOSS_LOB_HARMLESS(e->ai_data[2])) ? 0xFF
            : projectile_spawn_enemy_v((i16)miniboss_lob_x, (i16)miniboss_lob_y, 1, 0,
                (e->ai_data[3] & 1) && !BOSS_LOB_OWN_HIT(e->ai_data[2])
                    ? BOSS_LOB_DMG : e->damage);
        if (slot != 0xFF) {
            entity_t *s = &entities[slot];
            s->x = (ppos_t)(miniboss_lob_x - LOB_R);
            s->y = (ppos_t)(miniboss_lob_y - LOB_R);
            s->vx = s->vy = 0;
            s->hitbox = 0xEE;
            s->state_timer = 3;
        }
        fx_spawn(SPR_FX_IMPACT, 4, (i16)miniboss_lob_x - 8, (i16)miniboss_lob_y - 8, 12);
        fx_spawn(SPR_FX_IMPACT, 4, (i16)miniboss_lob_x, (i16)miniboss_lob_y, 12);
        room_shake(1, 6);
        sfx_play(SFX_HIT);
        camp_t = LOB_AGAIN;              // stay, and the next one is sooner
        return;
    }
    if ((miniboss_lob_t & 7) == 7) ring(miniboss_lob_x, miniboss_lob_y, LOB_R + 2, NET_TILE_AIM);
    // The ball, over every wall: up from the body and down on the ring.
    if (miniboss_lob_t <= fly && !(miniboss_lob_t & 1)) {
        u8 t = (u8)(fly - miniboss_lob_t);           // 0..fly
        i16 x0 = FIX8_TO_INT(e->x) + 4, y0 = FIX8_TO_INT(e->y) + 4;
        i16 x = x0 + (i16)(((i16)miniboss_lob_x - 4 - x0) * (i16)t) / LOB_FLY;
        i16 y = y0 + (i16)(((i16)miniboss_lob_y - 4 - y0) * (i16)t) / LOB_FLY;
        fx_spawn(NET_TILE_SHADOW, NET_PAL, x, y, 2);
        y -= (i16)((u16)t * (u8)(fly - t)) >> 3;
        if (y > (i16)room_camera_y) fx_spawn(NET_TILE_BALL, NET_PAL, x, y, 2);
    }
}

// 1: they have been on one spot out of its reach for too long.
static u8 camp(u8 close, u8 dt) {
    if (close || player_status_kind == QSTATUS_STOP || apart(camp_x, (u8)player.x) > CAMP_BOX
        || apart(camp_y, (u8)player.y) > CAMP_BOX) {
        camp_x = (u8)player.x;
        camp_y = (u8)player.y;
        camp_t = 0;
    } else while (dt--) camp_t += player.fire_cooldown ? 5 : 2;
    return camp_t >= (EASY ? CAMP_T + CAMP_T / 2 : CAMP_T);
}

u8 miniboss_net_tick(entity_t *e) BANKED {
    u8 late = e->ai_data[2] & LATE_MB_TAG;
    u8 x = (u8)FIX8_TO_INT(e->x), y = (u8)FIX8_TO_INT(e->y);
    u8 dx = apart(x, (u8)player.x), dy = apart(y, (u8)player.y);
    // Items 2 and 3, the Featherbarb and the Bubble Bolt, fly; the rest strike.
    u8 near = (u8)(player.starter_weapon - 2u) < 2u ? NET_NEAR : NET_CLOSE;
    u8 close = dx < near && dy < near;
    // Ice slows it to every other tick, and the hits of a hero who stands and
    // fires must not slow the answer: two ticks then. A stun still counts none.
    u8 dt = (u8)(entity_anim_counter - net_clock) > 1 ? 2 : 1;
    net_clock = entity_anim_counter;
    if (net_room != magic_room_serial) {
        net_room = magic_room_serial;
        miniboss_warp_t = miniboss_lob_t = camp_t = 0;
        net_rest = 0;
        net_hp = e->hp;
        net_hurt = 255;
        nowhere(e);
    }
    if (miniboss_warp_t) {
        // A hit may start its enraged phase, warp or not.
        u8 hit = late && e->hp < net_hp;
        net_hp = e->hp;
        camp(close, dt);
        if (dt > 1 && miniboss_warp_t > 1) warp_tick(e);
        return warp_tick(e) && !hit;
    }
    net_rest = net_rest > dt ? net_rest - dt : 0;
    if (e->hp < net_hp) net_hurt = 0;
    else if (net_hurt < 250) net_hurt += dt;
    net_hp = e->hp;

    // ---- it cannot get to them, and it is being shot for it
    if (!late || (e->ai_data[4] & 3) == LATE_MB_PHASE_REST) {
        // Nearer than it was, wherever the hero has gone since: a push back is
        // not, so it has that way to make good.
        if (close || (u8)(way(x, y) + 3u) <= way(net_x, net_y)) nowhere(e);
        else if ((e->state & W_ROUND)
                 && (apart(x, net_x) > NET_BOX || apart(y, net_y) > NET_BOX)) {
            // Along a wall it earns half its time back: a way round is no
            // reason to warp, going round for ever is.
            u8 t = miniboss_net_t >> 1;
            nowhere(e);
            miniboss_net_t = t;
        } else if (miniboss_net_t < 250) miniboss_net_t += dt;
        if (miniboss_net_t >= (EASY ? NET_STUCK + NET_STUCK / 3 : NET_STUCK) && net_hurt
                && net_hurt < NET_HURT && !net_rest && !miniboss_lob_t && pick(e)) {
            miniboss_warp_t = NET_WARN;
            art();
            sfx_play(SFX_PORTAL);
            return 1;
        }
    }

    // ---- the hero stands in one place, out of its reach
    if (miniboss_lob_t) {
        if (dt > 1 && miniboss_lob_t > 1) lob_tick(e);
        lob_tick(e);
        return 0;
    }
    if (camp(close, dt)) {
        miniboss_lob_x = (u8)(player.x + 8);
        miniboss_lob_y = (u8)(player.y + 10);
        miniboss_lob_t = EASY ? LOB_WARN + LOB_WARN / 2 : LOB_WARN;
        camp_t = 0;
        art();
        sfx_play(SFX_TICK);
    }
    return 0;
}

// ----------------------------------------------- the lob, for a Colossus (#1996)

// A hero who fires from one spot at a Colossus: only firing counts, about a
// second of it. A camp that starts near the last ring, soon after it, starts
// half way. Nothing counts while a Doom Strike omen or the Sun Golem's grid
// is up: the boss has handed out the safe squares then.
static u8 boss_lob_ago;          // ticks since the last one landed, to 255

static u8 boss_camp(u8 dt) {
    if (player_status_kind == QSTATUS_STOP || apart(camp_x, (u8)player.x) > CAMP_BOX
        || apart(camp_y, (u8)player.y) > CAMP_BOX) {
        camp_x = (u8)player.x;
        camp_y = (u8)player.y;
        camp_t = boss_lob_ago < BOSS_LOB_NEAR_T && apart(camp_x, (u8)(miniboss_lob_x - 8)) < BOSS_LOB_NEAR
            && apart(camp_y, (u8)(miniboss_lob_y - 10)) < BOSS_LOB_NEAR ? BOSS_LOB_AGAIN : 0;
    } else if (player.fire_cooldown) {
        while (dt--) camp_t += 5;
    }
    return camp_t >= (EASY ? BOSS_CAMP_T + BOSS_CAMP_T / 2 : BOSS_CAMP_T);
}

void boss_camp_tick(entity_t *e) BANKED {
    u8 dt = (u8)(entity_anim_counter - net_clock) > 1 ? 2 : 1;
    net_clock = entity_anim_counter;
    if (net_room != magic_room_serial) {
        net_room = magic_room_serial;
        miniboss_warp_t = miniboss_lob_t = 0;
        camp_t = 0;
        boss_lob_ago = 255;
    }
    if (boss_lob_ago < 255) boss_lob_ago += dt;
    if (miniboss_lob_t) {
        if (dt > 1 && miniboss_lob_t > 1) lob_tick(e);
        lob_tick(e);
        if (!miniboss_lob_t) {
            boss_lob_ago = 0;
            camp_t = BOSS_LOB_AGAIN;
        }
        return;
    }
    if (boss_doom_live() || (e->ai_data[2] == GOLEM_SKIN && sun_grid_up())) {
        camp_t = 0;
        return;
    }
    // Harkstone's skin is every giant's default: only its own stone counts.
    if (e->ai_data[2] == HARK_SKIN_NET && !(procgen_current_room_is_boss
        && gh_statue == GH_STATUE_UP && gh_statue_skin == HARK_SKIN_NET)) return;
    // The payback windows hold the count (they don't clear it): Harkstone's
    // open core and the Briar Crown's open mouth are there to be shot, and
    // the Thorn Wreath already moves a hero at the mouth (#1968).
    if ((e->ai_data[2] == HARK_SKIN_NET && hk_window) || (e->ai_data[2] == BRIAR_SKIN && br_bloom)) return;
    if (boss_camp(dt)) {
        miniboss_lob_x = (u8)(player.x + 8);
        miniboss_lob_y = (u8)(player.y + 10);
        miniboss_lob_t = EASY ? LOB_WARN + LOB_WARN / 2 : LOB_WARN;
        camp_t = 0;
        art();
        sfx_play(SFX_TICK);
    }
}

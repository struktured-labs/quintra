#pragma bank 45   // new files pin to bank 32 and up (Makefile); 44 is the trap framework's
// Glare Sentry (#1377): sweep, look, lock on, fire, rest. Placement lives
// with the other room traps (trap_hazards.c, trap_prepare_room); this file
// runs the sentries a room already has and draws their eyes.

#include <gb/gb.h>
#include <gb/cgb.h>

#include "audio/sfx.h"
#include "core/types.h"
#include "game/entity.h"
#include "game/oam_cap.h"
#include "game/player.h"
#include "game/projectile.h"
#include "game/room.h"
#include "game/status.h"
#include "game/trap_sentry.h"
#include "render/tiles.h"
#include "render/sentry_art.h"
#include "render/caster_fx_art.h"   // bas_art_have
#include "game/enemy_new_draw.h"    // nm_xo_hi

extern u8 entity_oam_high;

// cos of (i * 2pi / 64), scaled by 32; sin is cos 16 steps back.
u8 trap_sentry_count;

static const i8 cos64[64] = {
    32, 32, 31, 31, 30, 28, 27, 25, 23, 20, 18, 15, 12, 9, 6, 3,
    0, -3, -6, -9, -12, -15, -18, -20, -23, -25, -27, -28, -30, -31, -31, -32,
    -32, -32, -31, -31, -30, -28, -27, -25, -23, -20, -18, -15, -12, -9, -6, -3,
    0, 3, 6, 9, 12, 15, 18, 20, 23, 25, 27, 28, 30, 31, 31, 32,
};
// atan(t / 32) in heading units (a quarter turn is 64), t = 0..32.
static const u8 atan32[33] = {
    0, 1, 3, 4, 5, 6, 8, 9, 10, 11, 12, 13, 15, 16, 17, 18, 19,
    20, 21, 22, 23, 24, 25, 25, 26, 27, 28, 29, 29, 30, 31, 31, 32,
};

#define COS(h) (cos64[(u8)(h) >> 2])
#define SIN(h) (cos64[(u8)((u8)((h) >> 2) - 16u) & 63u])

// Heading of (dx, dy): 0 east, 64 south, 128 west, 192 north.
static u8 heading_of(i16 dx, i16 dy) {
    u8 ax = (u8)(dx < 0 ? -dx : dx);
    u8 ay = (u8)(dy < 0 ? -dy : dy);
    u8 a;
    if (!ax && !ay) return 0;
    if (ax >= ay) a = atan32[(u8)(((u16)ay << 5) / ax)];
    else a = (u8)(64u - atan32[(u8)(((u16)ax << 5) / ay)]);
    if (dx >= 0) return dy >= 0 ? a : (u8)(0u - a);
    return dy >= 0 ? (u8)(128u - a) : (u8)(128u + a);
}

// (v * scale) / 32, rounded half away from zero.
static i8 scale32(i8 v, u8 scale) {
    i16 p = (i16)v * scale;
    return p >= 0 ? (i8)((p + 16) >> 5) : (i8)(-((16 - p) >> 5));
}

// The tiles that stop a hostile shot (projectile_hostile.c) also stop the
// sentry's sight, so it only locks on when its bolt could reach you.
static u8 sight_blocker(u8 t) {
    return t == BGT_WALL || t == BGT_PILLAR || t == BGT_TREE
        || t == BGT_CRYSTAL || t == BGT_WALL_CRACK || t == BGT_WALL_BOMB
        || t == BGT_POT;
}

// A 4 px walk from the eye to the hero's middle.
static u8 clear_sight(u8 cx, u8 cy, i16 dx, i16 dy) {
    u8 n, k, ax = (u8)(dx < 0 ? -dx : dx), ay = (u8)(dy < 0 ? -dy : dy);
    u16 fx = (u16)cx << 8, fy = (u16)cy << 8;
    i16 sx, sy;
    n = (u8)((ax > ay ? ax : ay) >> 2);
    if (!n) return 1;
    sx = (i16)((dx << 8) / n);
    sy = (i16)((dy << 8) / n);
    for (k = 1; k < n; ++k) {
        fx = (u16)(fx + sx);
        fy = (u16)(fy + sy);
        if (sight_blocker(room_tile_at_px((i16)(fx >> 8), (i16)(fy >> 8))))
            return 0;
    }
    return 1;
}

#define BOLT_SPEED 3
#define BOLT_STEER_FRAMES 40   // past the 56 px range at 3 px a frame

// Pixels along one axis after t frames of flight: c is that axis's cosine
// (x32), rounded half away from zero.
static i16 line_off(i8 c, u8 t) {
    i16 p = (i16)c * (i16)(BOLT_SPEED * t);
    return p >= 0 ? (i16)((p + 16) >> 5) : (i16)-((16 - p) >> 5);
}

static void fire(u8 i) {
    u8 actor = status_enemy_actor;
    u8 h = SENTRY_S->head[i];
    i8 vx = scale32(COS(h), BOLT_SPEED), vy = scale32(SIN(h), BOLT_SPEED);
    // The eye is the dome's middle; an 8x8 shot centred there.
    i16 px = (i16)((u16)SENTRY_S->x[i] << 3) + 4;
    i16 py = (i16)((u16)SENTRY_S->y[i] << 3) + 4;
    // Not an enemy's shot: no status payload, no Mute or Blind roll.
    status_enemy_actor = 0xFF;
    SENTRY_S->bolt[i] = projectile_spawn_enemy_v(px, py, vx, vy,
        SENTRY_BOLT_DAMAGE);
    SENTRY_S->bolt_t[i] = 0;
    status_enemy_actor = actor;
    sfx_play(SFX_FIRE);
}

// A shot moves whole pixels a frame, so a fixed (vx, vy) of length 3 can
// only point in a few directions: up to 9 degrees off the aim, which misses
// a hero standing still near the edge of the range. While the bolt flies
// the sentry sets its step each frame so it stays on the exact line it
// froze at lock: never toward where the hero is now, so a step aside still
// dodges it. It lets go once the slot holds anything else (a hit or a wall
// ended the bolt, a reflect made it the hero's, or another shot took it).
static void steer(u8 i) {
    u8 k = SENTRY_S->bolt[i], t, h;
    entity_t *e;
    i16 tx, ty;
    if (k >= MAX_ENTITIES) return;
    e = &entities[k];
    t = ++SENTRY_S->bolt_t[i];
    if (t > BOLT_STEER_FRAMES || !(e->flags & EF_ACTIVE)
        || e->type != ENT_PROJECTILE || (e->flags & EF_PLAYER_PROJ)
        || e->damage != SENTRY_BOLT_DAMAGE || e->ai_data[5]) {
        SENTRY_S->bolt[i] = 0xFF;
        return;
    }
    h = SENTRY_S->head[i];
    tx = (i16)((u16)SENTRY_S->x[i] << 3) + 4 + line_off(COS(h), t);
    ty = (i16)((u16)SENTRY_S->y[i] << 3) + 4 + line_off(SIN(h), t);
    tx -= e->x;
    ty -= e->y;
    // Its own bolt is never more than a step off the line; anything further
    // is another shot that took the slot (the shot's tile is no tell: the
    // shot shapes of #508 replace it in flight).
    if (tx > 5 || tx < -5 || ty > 5 || ty < -5) {
        SENTRY_S->bolt[i] = 0xFF;
        return;
    }
    if (!tx && !ty) return;   // a zero step would read as a dead shot
    e->vx = (i8)tx;
    e->vy = (i8)ty;
}

void trap_sentry_tick(void) BANKED {
    u8 i;
    // A Basilisk's or Fuse Hurler's blast art (bank-1 OBJ 26..39) overwrote
    // the eye: placement skips their rooms, but a wave can bring one. The
    // sentry then sleeps for the rest of the visit, a plain dome.
    if (bas_art_have) return;
    for (i = 0; i < trap_sentry_count; ++i) {
        // The bolt's middle at launch (fire: an 8x8 shot at +4, a 6x6 box
        // whose middle is +3 on that), so a hero who stands still is hit.
        u8 cx = (u8)((SENTRY_S->x[i] << 3) + 7);
        u8 cy = (u8)((SENTRY_S->y[i] << 3) + 7);
        u8 phase = SENTRY_S->phase[i];
        if (phase == SENTRY_PHASE_SWEEP) {
            i16 dx, dy;
            u8 h;
            SENTRY_S->head[i] = (u8)(SENTRY_S->head[i] + SENTRY_SWEEP_STEP);
            // Look every fourth frame, the two sentries on different frames.
            if (((u8)sys_time + i) & 3) continue;
            // The hero's hurtbox middle (aabb_overlap_player: +5..+11 across,
            // +9..+15 down), not the sprite's.
            dx = (i16)(player.x + 8) - cx;
            dy = (i16)(player.y + 12) - cy;
            if (dx > SENTRY_RANGE_PX || dx < -SENTRY_RANGE_PX
                || dy > SENTRY_RANGE_PX || dy < -SENTRY_RANGE_PX) continue;
            if ((u16)(dx * dx + dy * dy)
                > (u16)SENTRY_RANGE_PX * SENTRY_RANGE_PX) continue;
            h = heading_of(dx, dy);
            {
                i8 off = (i8)(u8)(h - SENTRY_S->head[i]);
                if (off > SENTRY_HALF_CONE || off < -SENTRY_HALF_CONE) continue;
            }
            if (!clear_sight(cx, cy, dx, dy)) continue;
            // Lock: the eye snaps to the hero and the aim freezes there.
            SENTRY_S->head[i] = h;
            SENTRY_S->phase[i] = SENTRY_PHASE_LOCK;
            SENTRY_S->timer[i] = 0;
            sfx_play(SFX_TICK);
        } else if (phase == SENTRY_PHASE_LOCK) {
            if (++SENTRY_S->timer[i] < SENTRY_LOCK_FRAMES) {
                // A second, higher tick halfway: the cue rises to the shot.
                if (SENTRY_S->timer[i] == (SENTRY_LOCK_FRAMES >> 1))
                    sfx_play(SFX_TICK);
                continue;
            }
            fire(i);
            SENTRY_S->phase[i] = SENTRY_PHASE_REST;
            SENTRY_S->timer[i] = 0;
        } else {
            steer(i);
            if (++SENTRY_S->timer[i] < SENTRY_REST_FRAMES) continue;
            SENTRY_S->phase[i] = SENTRY_PHASE_SWEEP;
            SENTRY_S->timer[i] = 0;
        }
    }
}

static u8 put(u8 oam, u8 sx, u8 sy, u8 tile, u8 prop) {
    OAM_item_t *it = &shadow_OAM[oam];
    it->y = sy;
    it->x = sx;
    it->tile = tile;
    it->prop = prop;
    return (u8)(oam + 1);
}

// Cone dots: two along the heading, out to the edge of its range, and two at
// the cone's edges between them.
#define SENTRY_DOTS 4
static const u8 dot_dist[SENTRY_DOTS] = { 20, 36, 36, 52 };
static const i8 dot_turn[SENTRY_DOTS] = { 0, -SENTRY_HALF_CONE, SENTRY_HALF_CONE, 0 };

void trap_sentry_draw(void) BANKED {
    u8 i, k, oam = entity_oam_high;
    if (bas_art_have) return;   // asleep: see trap_sentry_tick
    // Above the new monsters' extras too, which never raise entity_oam_high.
    if (nm_xo_hi > oam) oam = nm_xo_hi;
    for (i = 0; i < trap_sentry_count; ++i) {
        // World middle of the dome, then screen space (OAM is +8, +16).
        i16 mx = (i16)((u16)SENTRY_S->x[i] << 3) + 8 - room_camera_x;
        i16 my = (i16)((u16)SENTRY_S->y[i] << 3) + 8 - room_camera_y;
        u8 h = SENTRY_S->head[i], phase = SENTRY_S->phase[i];
        u8 pal = SENTRY_PAL_CALM;
        if (mx < -48 || mx > 160 + 48 || my < -48 || my > 144 + 48) continue;
        if (phase == SENTRY_PHASE_LOCK
            && (SENTRY_S->timer[i] >= SENTRY_LOCK_FRAMES - 12
                || (SENTRY_S->timer[i] & 4))) pal = SENTRY_PAL_HOT;
        if (mx >= -4 && mx <= 164 && my >= -4 && my <= 148) {
            // The pupil looks along the heading; resting, it stays centred.
            i8 px = phase == SENTRY_PHASE_REST ? 0 : scale32(COS(h), 2);
            i8 py = phase == SENTRY_PHASE_REST ? 0 : scale32(SIN(h), 2);
            if (oam + 2 > entity_oam_cap) break;
            oam = put(oam, (u8)(mx + 4 + px), (u8)(my + 12 + py),
                SENTRY_OBJ_PUPIL, pal);
            oam = put(oam, (u8)(mx + 4), (u8)(my + 12), SENTRY_OBJ_EYE, pal);
        }
        // Resting: no cone, so the safe window reads at a glance.
        if (phase == SENTRY_PHASE_REST) continue;
        for (k = 0; k < SENTRY_DOTS; ++k) {
            u8 hk = (u8)(h + dot_turn[k]);
            i16 dx = mx + scale32(COS(hk), dot_dist[k]);
            i16 dy = my + scale32(SIN(hk), dot_dist[k]);
            if (dx < -4 || dx > 164 || dy < -4 || dy > 148) continue;
            if (oam >= entity_oam_cap) break;
            // Dots may flicker on a crowded line; the eye never does.
            oam = put(oam, (u8)(dx + 4), (u8)(dy + 12), SENTRY_OBJ_DOT,
                (u8)(pal | OAM_CAP_LOW));
        }
    }
    entity_oam_high = oam;
}

void trap_sentry_load_art(void) BANKED {
    CRITICAL {
        VBK_REG = 1;
        set_bkg_data(BGT_SENTRY, 1, sentry_body_quarter);
        set_sprite_data(SENTRY_OBJ_EYE, 3, sentry_obj_tiles);
        VBK_REG = 0;
    }
}

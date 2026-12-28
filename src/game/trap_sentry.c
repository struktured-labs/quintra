#pragma bank 64   // with its art; 45, where it began, is full (#1923)
// Glarestone and Cragmortar, the stone guardians (#1377, #1923): sweep, look,
// lock on, fire, rest. Placement lives
// with the other room traps (trap_hazards.c, trap_prepare_room); this file
// runs the sentries a room already has and draws their eyes.

#include <gb/gb.h>
#include <gb/cgb.h>

#include "audio/guardian_sfx.h"
#include "audio/sfx.h"
#include "core/types.h"
#include "game/entity.h"
#include "game/oam_cap.h"
#include "game/player.h"
#include "game/projectile.h"
#include "game/room.h"
#include "game/run_state.h"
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

u8 sentry_damage(void) BANKED {
    u8 cost = run_state.bosses_beaten >= 5 ? SENTRY_COST_LATE : SENTRY_COST;
    return (u8)(cost + status_player_effective_stat(QSTATUS_STAT_DEF));
}

// The hit is an enemy shot put on the hero, so a ward, a reflect and a Phoenix
// answer it as they do any other.
static void strike(u8 i, u8 damage) {
    u8 actor = status_enemy_actor;
    SENTRY_S->spent[i] = 1;
    // Not an enemy's shot: no status payload, no Mute or Blind roll.
    status_enemy_actor = 0xFF;
    projectile_spawn_enemy_v((i16)player.x + 5, (i16)player.y + 9, 0, 1, damage);
    status_enemy_actor = actor;
}

// px from the eye along heading h to the first wall, at most the range.
static u8 line_length(u8 cx, u8 cy, u8 h) {
    u8 d;
    for (d = 12; d < SENTRY_RANGE_PX; d += 4)
        if (sight_blocker(room_tile_at_px((i16)cx + scale32(COS(h), d),
                                          (i16)cy + scale32(SIN(h), d)))) break;
    return d;
}

// The hero's middle is on the burning line: along it and across it, in 32nds.
static u8 on_beam(u8 i, i16 dx, i16 dy) {
    u8 h = SENTRY_S->head[i];
    i16 along = (dx * COS(h) + dy * SIN(h)) >> 5;
    i16 across = (dy * COS(h) - dx * SIN(h)) >> 5;
    return along > 0 && along <= (i16)SENTRY_S->aim[i] + 4
        && across <= SENTRY_BEAM_HALF && across >= -SENTRY_BEAM_HALF;
}

static u8 shown(i16 x, i16 y) {
    x -= room_camera_x;
    y -= room_camera_y;
    return x > -8 && x < 168 && y > -8 && y < 144;
}

// A guardian is heard when it is on screen, or the lobber's mark is: its ball
// comes from any distance. The beam (56 px) never reaches a hero whose screen
// does not show its statue.
static u8 heard(u8 i, u8 lob, u8 cx, u8 cy) {
    return shown(cx, cy) || (lob && shown(SENTRY_S->head[i], SENTRY_S->aim[i]));
}

void trap_sentry_tick(void) BANKED {
    u8 i, lob;
    u8 lock = RUN_IS_EASY() ? SENTRY_LOCK_EASY : SENTRY_LOCK_FRAMES;
    // A wave brought a Basilisk or a Fuse Hurler (placement skips their rooms):
    // the guardian sleeps for the rest of the visit, a plain block. One of them
    // is enough. (Its art used to be lost to theirs as well.)
    if (bas_art_have) return;
    lob = SENTRY_IS_LOBBER();
    for (i = 0; i < trap_sentry_count; ++i) {
        u8 cx = (u8)((SENTRY_S->x[i] << 3) + 8);
        u8 cy = (u8)((SENTRY_S->y[i] << 3) + 8);
        // The hero's hurtbox middle (aabb_overlap_player: +5..+11 across,
        // +9..+15 down), not the sprite's.
        i16 dx = (i16)(player.x + 8) - cx, dy = (i16)(player.y + 12) - cy;
        u8 phase = SENTRY_S->phase[i];
        if (phase == SENTRY_PHASE_SWEEP) {
            u8 h, range = lob ? LOBBER_RANGE_PX : SENTRY_RANGE_PX;
            if (!lob) SENTRY_S->head[i] = (u8)(SENTRY_S->head[i] + SENTRY_SWEEP_STEP);
            // Look every fourth frame, the two sentries on different frames.
            if (((u8)sys_time + i) & 3) continue;
            if (dx > range || dx < -(i16)range || dy > range || dy < -(i16)range) continue;
            if (lob) {
                // The mark is where they stand, so it is always in the room.
                SENTRY_S->head[i] = (u8)(player.x + 8);
                SENTRY_S->aim[i] = (u8)(player.y + 12);
            } else {
                i8 off;
                if ((u16)(dx * dx + dy * dy)
                    > (u16)SENTRY_RANGE_PX * SENTRY_RANGE_PX) continue;
                h = heading_of(dx, dy);
                off = (i8)(u8)(h - SENTRY_S->head[i]);
                if (off > SENTRY_HALF_CONE || off < -SENTRY_HALF_CONE) continue;
                if (!clear_sight(cx, cy, dx, dy)) continue;
                // Lock: the eye snaps to the hero and the aim freezes there.
                SENTRY_S->head[i] = h;
                SENTRY_S->aim[i] = line_length(cx, cy, h);
            }
            SENTRY_S->phase[i] = SENTRY_PHASE_LOCK;
            SENTRY_S->timer[i] = 0;
            SENTRY_S->spent[i] = 0;
            if (!heard(i, lob, cx, cy)) continue;
            if (lob) sfx_play(SFX_TICK);
            else guard_sfx(i, GUARD_LOCK, 0);
        } else if (phase == SENTRY_PHASE_LOCK) {
            if (++SENTRY_S->timer[i] < lock) {
                if (heard(i, lob, cx, cy)) {
                    // A second tick halfway: the shot is near.
                    if (SENTRY_S->timer[i] == (lock >> 1)) sfx_play(SFX_TICK);
                    else if (!lob) guard_sfx(i, GUARD_LOCK, SENTRY_S->timer[i]);
                }
                continue;
            }
            // A wall raised since the lock stops the beam too.
            if (!lob) SENTRY_S->aim[i] = line_length(cx, cy, SENTRY_S->head[i]);
            SENTRY_S->phase[i] = SENTRY_PHASE_FIRE;
            SENTRY_S->timer[i] = 0;
            if (heard(i, lob, cx, cy))
                guard_sfx(i, lob ? GUARD_BELL : GUARD_ZAP, 0);
        } else if (phase == SENTRY_PHASE_FIRE) {
            u8 t = ++SENTRY_S->timer[i];
            u8 loud = heard(i, lob, cx, cy);
            if (loud && (!lob || t < LOBBER_FLY_FRAMES))
                guard_sfx(i, lob ? GUARD_BELL : GUARD_ZAP, t);
            if (lob) {
                i16 mx = (i16)(player.x + 8) - SENTRY_S->head[i];
                i16 my = (i16)(player.y + 12) - SENTRY_S->aim[i];
                if (t < LOBBER_FLY_FRAMES) continue;
                fx_spawn(SPR_FX_IMPACT, 4, (i16)SENTRY_S->head[i] - 4,
                         (i16)SENTRY_S->aim[i] - 4, 14);
                if (loud) guard_sfx(i, GUARD_BOOM, 0);
                if (mx <= LOBBER_RADIUS && mx >= -LOBBER_RADIUS
                    && my <= LOBBER_RADIUS && my >= -LOBBER_RADIUS)
                    strike(i, (u8)(sentry_damage() + LOBBER_COST_EXTRA));
            } else {
                if (!SENTRY_S->spent[i] && !player.iframes && on_beam(i, dx, dy))
                    strike(i, sentry_damage());
                if (t < SENTRY_BEAM_FRAMES) continue;
            }
            SENTRY_S->phase[i] = SENTRY_PHASE_REST;
            SENTRY_S->timer[i] = 0;
        } else {
            u8 t = ++SENTRY_S->timer[i];
            if (lob && t <= GUARD_BOOM_TICKS && heard(i, lob, cx, cy))
                guard_sfx(i, GUARD_BOOM, t);
            if (t >= (lob ? LOBBER_REST_FRAMES : SENTRY_REST_FRAMES)) {
                SENTRY_S->phase[i] = SENTRY_PHASE_SWEEP;
                SENTRY_S->timer[i] = 0;
            }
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

// One OBJ at the world pixel (x, y) of its middle, if it is on screen.
static u8 put_world(u8 oam, i16 x, i16 y, u8 tile, u8 prop) {
    x -= room_camera_x;
    y -= room_camera_y;
    if (x < -4 || x > 164 || y < -4 || y > 148 || oam >= entity_oam_cap) return oam;
    return put(oam, (u8)(x + 4), (u8)(y + 12), tile, prop);
}

static u8 lobber_draw(u8 i, u8 oam, i16 cx, i16 cy, u8 hot) {
    i16 mx = SENTRY_S->head[i], my = SENTRY_S->aim[i];
    u8 k, t = SENTRY_S->timer[i], phase = SENTRY_S->phase[i];
    // The mark's ring: its corners are the edge of the strike. Never dropped
    // (no OAM_CAP_LOW): it is the only thing to read.
    for (k = 0; k < 4; ++k)
        oam = put_world(oam, mx + ((k & 1) ? LOBBER_RADIUS : -LOBBER_RADIUS),
                        my + ((k & 2) ? LOBBER_RADIUS : -LOBBER_RADIUS),
                        LOBBER_OBJ_RING, SENTRY_PAL_HOT);
    if (phase == SENTRY_PHASE_LOCK)
        return put_world(oam, cx, cy, LOBBER_OBJ_BALL, hot);
    // In flight: the shadow crosses the floor, the shot rises and falls over it.
    cx += ((mx - cx) * t) >> 5;                // LOBBER_FLY_FRAMES 32
    cy += ((my - cy) * t) >> 5;
    oam = put_world(oam, cx, cy - (((u16)t * (u8)(LOBBER_FLY_FRAMES - t) * 3u) >> 4),
                    LOBBER_OBJ_BALL, SENTRY_PAL_HOT);
    return put_world(oam, cx, cy, LOBBER_OBJ_SHADOW, SENTRY_PAL_HOT);
}

void trap_sentry_draw(void) BANKED {
    u8 i, k, lob, oam = entity_oam_high;
    if (bas_art_have) return;   // asleep: see trap_sentry_tick
    lob = SENTRY_IS_LOBBER();
    // Above the new monsters' extras too, which never raise entity_oam_high.
    if (nm_xo_hi > oam) oam = nm_xo_hi;
    for (i = 0; i < trap_sentry_count; ++i) {
        i16 cx = (i16)((u16)SENTRY_S->x[i] << 3) + 8;
        i16 cy = (i16)((u16)SENTRY_S->y[i] << 3) + 8;
        u8 h = SENTRY_S->head[i], phase = SENTRY_S->phase[i];
        u8 pal = SENTRY_PAL_CALM;
        if (phase == SENTRY_PHASE_FIRE
            || (phase == SENTRY_PHASE_LOCK
                && (SENTRY_S->timer[i] >= SENTRY_LOCK_FRAMES - 12
                    || (SENTRY_S->timer[i] & 4)))) pal = SENTRY_PAL_HOT;
        if (lob) {
            // Waiting or resting: an empty mouth.
            if (phase & 1) oam = lobber_draw(i, oam, cx, cy, pal);
            continue;
        }
        // The pupil looks along the heading; resting, it stays centred.
        if (phase == SENTRY_PHASE_REST)
            oam = put_world(oam, cx, cy, SENTRY_OBJ_PUPIL, pal);
        else oam = put_world(oam, cx + scale32(COS(h), 2), cy + scale32(SIN(h), 2),
                             SENTRY_OBJ_PUPIL, pal);
        oam = put_world(oam, cx, cy, SENTRY_OBJ_EYE, pal);
        // Resting: no cone, so the safe window reads at a glance.
        if (phase == SENTRY_PHASE_REST) continue;
        if (phase == SENTRY_PHASE_SWEEP) {
            for (k = 0; k < SENTRY_DOTS; ++k) {
                u8 hk = (u8)(h + dot_turn[k]);
                // Dots may flicker on a crowded line; the eye never does.
                oam = put_world(oam, cx + scale32(COS(hk), dot_dist[k]),
                                cy + scale32(SIN(hk), dot_dist[k]),
                                SENTRY_OBJ_DOT, (u8)(pal | OAM_CAP_LOW));
            }
            continue;
        }
        // Locked: the line it will burn, to where it ends. Then the beam.
        for (k = 15; k < SENTRY_S->aim[i]; k += phase == SENTRY_PHASE_FIRE ? 7 : 10)
            oam = put_world(oam, cx + scale32(COS(h), k), cy + scale32(SIN(h), k),
                            phase == SENTRY_PHASE_FIRE ? SENTRY_OBJ_BEAM : SENTRY_OBJ_DOT,
                            pal);
    }
    entity_oam_high = oam;
}

void trap_sentry_load_art(void) BANKED {
    u8 lob = SENTRY_IS_LOBBER();
    CRITICAL {
        VBK_REG = 1;
        set_bkg_data(BGT_SENTRY, 1, sentry_body_quarter + (lob ? 16 : 0));
        set_sprite_data(SENTRY_OBJ, 4, sentry_obj_tiles + (lob ? 64 : 0));
        VBK_REG = 0;
    }
}

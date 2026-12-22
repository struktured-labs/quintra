#pragma bank 34
/* Lane-13 "odd" bodies: one composable behavior AI (movement x attack) and
   the 16x16 hostile shots those attacks throw. Spec:
   docs/superpowers/specs/2026-12-07-odd-monsters.md

   Movements decide where the body goes and when an attack starts; the
   attack layer (atk_*) owns the aim, the telegraph and the shot, keyed on
   def->ai_p1 alone. Any movement therefore pairs with any attack.

   Enemy scratch (ai_data):
     [0] enemy id  [1] TIMER  [2] PHASE  [3] FLAGS (bit 7 initialised,
     bit 6 buried, bit 5 sidestep axis, bits 2-4 aim, bit 1 direction;
     bit 0 unused; since #1298 only ENEMY_STONE_SENTINEL reads it as the
     Colossus flag, see ENEMY_IS_COLOSSUS)
     [4] MB  [5] CD (attack clock)  [6] MA  [7] hit flash
   Aim: 1 down, 2 up, 3 right, 4 left.
   Big shot scratch (hostile ENT_PROJECTILE, ai_data[6] = PROJ_AUX_ODD_SHOT):
     [0] kind  [1] age  [2] owner slot  [3]/[4] sub-pixel accumulators
     [5] stays 0 (status.c reads it as a hostile shot's source id)
     [7] orb hit flash; state 0 outbound, 1 returning (glaive);
     hp = orb hit points */

#include <gb/gb.h>
#include <string.h>
#include "audio/sfx.h"
#include "core/rng.h"
#include "core/types.h"
#include "game/enemy_curve.h"
#include "game/mid_litter.h"
#include "game/dungeon_director.h"
#include "game/enemy_ai.h"
#include "game/enemy_def.h"
#include "game/enemy_odd.h"
#include "game/entity.h"
#include "game/hue_mimic.h"
#include "game/pack_alpha.h"
#include "game/player.h"
#include "game/projectile.h"
#include "game/room.h"
#include "game/run_state.h"
#include "render/odd_art.h"
#include "render/tiles.h"
#include "content.h"

BANKREF(odd_monster_update)

extern u8 entity_anim_counter;
extern u8 entity_oam_cap;

#define TIMER e->ai_data[1]
#define PHASE e->ai_data[2]
#define FLAGS e->ai_data[3]
#define MB    e->ai_data[4]
#define CD    e->ai_data[5]
#define MA    e->ai_data[6]
#define FLASH e->ai_data[7]
#define F_INIT 0x80
#define F_DIR  0x02
#define F_AIM  0x1C
#define F_SIDE_Y 0x20   /* MirrorHero sidestep axis */

#define AIM_DOWN  1
#define AIM_UP    2
#define AIM_RIGHT 3
#define AIM_LEFT  4

/* 32-step sine, amplitude 127. */
static const i8 sin32[32] = {
    0, 25, 49, 71, 90, 106, 117, 125, 127, 125, 117, 106, 90, 71, 49, 25,
    0, -25, -49, -71, -90, -106, -117, -125, -127, -125, -117, -106, -90,
    -71, -49, -25,
};
/* Aim 1..4 -> unit step. */
static const i8 aim_dx[5] = { 0, 0, 0, 1, -1 };
static const i8 aim_dy[5] = { 0, 1, -1, 0, 0 };

static u8 slot_of(const entity_t *e) {
    return (u8)(e - entities);
}

static i8 sgn(i16 v) { return v > 0 ? 1 : v < 0 ? (i8)-1 : 0; }
static i16 iabs(i16 v) { return v < 0 ? -v : v; }

static u8 tell_ticks(u8 t) {
    return RUN_IS_EASY() ? (u8)(t + (t >> 2)) : t;
}

/* Telegraph flash: the shared hit-flash path blinks the body. */
static void tell_flash(entity_t *e, u8 clock) {
    if ((clock & 3) == 0) FLASH = 4;
}

/* A 16x16 body fits with its 13x13 hitbox at (x, y). */
static u8 body_clear(i16 x, i16 y) {
    if (x < 8 || y < 8) return 0;
    if (x + 15 >= (i16)room_world_width || y + 15 >= (i16)room_world_height)
        return 0;
    return room_tile_walkable(room_tile_at_px(x + 1, y + 1))
        && room_tile_walkable(room_tile_at_px(x + 14, y + 1))
        && room_tile_walkable(room_tile_at_px(x + 1, y + 14))
        && room_tile_walkable(room_tile_at_px(x + 14, y + 14));
}

/* Live odd shots of one class: mines, or every other (big) kind. */
static u8 odd_shots_live(u8 mines) {
    u8 i, n = 0;
    for (i = 0; i < MAX_ENTITIES; ++i) {
        entity_t *s = &entities[i];
        if ((s->flags & EF_ACTIVE) && s->type == ENT_PROJECTILE
            && s->ai_data[6] == PROJ_AUX_ODD_SHOT
            && ((s->ai_data[0] == ODD_SHOT_MINE) == mines)) n++;
    }
    return n;
}

static u8 hostile_shots_live(void) {
    u8 i, n = 0;
    for (i = 0; i < MAX_ENTITIES; ++i)
        if ((entities[i].flags & EF_ACTIVE) && entities[i].type == ENT_PROJECTILE
            && !(entities[i].flags & EF_PLAYER_PROJ)) n++;
    return n;
}

/* Per kind: first tile, frames of life. */
static const u8 shot_tile[5] = {
    ODD_TILE_ORB, ODD_TILE_GLAIVE, ODD_TILE_BOULDER, ODD_TILE_LANCE_H,
    ODD_TILE_MINE,
};
static const u8 shot_life[5] = { 180, 150, 90, 90, 150 };

/* 12x12 collision box drawn as a 16x16 picture two pixels outside it. */
static u8 big_shot_spawn(i16 cx, i16 cy, u8 kind, u8 owner, u8 dmg, u8 pal) {
    u8 idx;
    entity_t *s;
    if (kind == ODD_SHOT_MINE) {
        if (odd_shots_live(1) >= ODD_MINE_MAX) return 0xFF;
    } else if (odd_shots_live(0) >= ODD_BIG_SHOT_MAX) return 0xFF;
    idx = entity_spawn(ENT_PROJECTILE);
    if (idx == 0xFF) return 0xFF;
    s = &entities[idx];
    s->x = FIX8(cx - 6);
    s->y = FIX8(cy - 6);
    s->hitbox = 0xCC;
    s->damage = dmg;
    s->hp = kind == ODD_SHOT_ORB ? 3 : 1;
    s->state_timer = shot_life[kind];
    s->palette = (u8)((pal & 7) | ODD_BODY_BANK);
    s->sprite_tile = shot_tile[kind];
    s->ai_data[0] = kind;
    s->ai_data[2] = owner;
    s->ai_data[6] = PROJ_AUX_ODD_SHOT;
    return idx;
}

/* FX markers (landing shadow, dirt mound, aim dots): n pieces at
   (x + i*sx, y + i*sy), tagged (tag, owner, i) and refreshed every frame
   so they vanish three frames after the caller stops. flip_odd mirrors
   every odd piece (the two halves of a shadow). */
static void markers(u8 owner, u8 tag, u8 n, i16 x, i16 y, i8 sx, i8 sy,
                    u8 tile, u8 pal, u8 flip_odd) {
    u8 i, have = 0;
    for (i = 0; i < MAX_ENTITIES; ++i) {
        entity_t *f = &entities[i];
        u8 k = f->ai_data[2];
        if (!(f->flags & EF_ACTIVE) || f->type != ENT_FX
            || f->ai_data[0] != tag || f->ai_data[1] != owner) continue;
        if (k >= n) { f->state_timer = 1; continue; }
        f->state_timer = 3;
        f->x = FIX8(x + (i16)sx * k);
        f->y = FIX8(y + (i16)sy * k);
        have |= (u8)(1 << k);
    }
    for (i = 0; i < n; ++i) {
        u8 k;
        if (have & (1 << i)) continue;
        k = fx_spawn(tile,
            (u8)(pal | ODD_BODY_BANK | ((flip_odd && (i & 1)) ? S_FLIPX : 0)),
            x + (i16)sx * i, y + (i16)sy * i, 3);
        if (k == 0xFF) continue;
        entities[k].ai_data[0] = tag;
        entities[k].ai_data[1] = owner;
        entities[k].ai_data[2] = i;
    }
}

/* Two-piece dark oval under (x, y): landing shadow or dirt mound. */
static void shadow_at(u8 owner, i16 x, i16 y) {
    markers(owner, ODD_FX_SHADOW, 2, x, y, 8, 0, ODD_TILE_SHADOW, 0, 1);
}

/* ------------------------------------------------------------ attacks */

static void shockwave(entity_t *e, u8 dmg) {
    i16 cx = FIX8_TO_INT(e->x) + 4, cy = FIX8_TO_INT(e->y) + 8;
    static const i8 rdx[8] = { 1, 1, 0, -1, -1, -1, 0, 1 };
    static const i8 rdy[8] = { 0, 1, 1, 1, 0, -1, -1, -1 };
    u8 d;
    room_shake(1, 6);
    sfx_play(SFX_ROAR);
    /* A crowded screen keeps only the four cardinal embers. */
    for (d = 0; d < 8; ++d) {
        if ((d & 1) && hostile_shots_live() > 12) continue;
        projectile_spawn_enemy_v(cx, cy, rdx[d], rdy[d], dmg);
    }
}

static u8 aim_get(entity_t *e) { return (u8)((FLAGS & F_AIM) >> 2); }

static void aim_set(entity_t *e, u8 a) {
    FLAGS = (u8)((FLAGS & (u8)~F_AIM) | (u8)(a << 2));
}

/* Dominant axis from the body's centre toward the hero's. */
static u8 aim_at_hero(entity_t *e) {
    i16 dx = (i16)player.x + 4 - (FIX8_TO_INT(e->x) + 8);
    i16 dy = (i16)player.y + 4 - (FIX8_TO_INT(e->y) + 8);
    if (iabs(dx) >= iabs(dy)) return dx >= 0 ? AIM_RIGHT : AIM_LEFT;
    return dy >= 0 ? AIM_DOWN : AIM_UP;
}

/* Room for this attack's shot right now (the caps are per room). */
static u8 atk_can_fire(const enemy_def_t *def) {
    if (def->ai_p1 == ODD_ATK_SHOCKWAVE) return 1;
    if (def->ai_p1 == ODD_ATK_MINES) return odd_shots_live(1) < ODD_MINE_MAX;
    return odd_shots_live(0) < ODD_BIG_SHOT_MAX;
}

static u8 atk_tell_len(const enemy_def_t *def) {
    return tell_ticks(def->ai_p1 == ODD_ATK_LANCE ? 36
        : def->ai_p1 == ODD_ATK_HOMING_ORB ? 30 : 24);
}

/* Start a telegraph: lock the aim (0 = toward the hero). */
static void atk_begin(entity_t *e, u8 aim) {
    aim_set(e, aim ? aim : aim_at_hero(e));
    sfx_play(SFX_TICK);
}

/* One telegraph frame: the body flashes; a Lance also draws its line. */
static void atk_tell(entity_t *e, const enemy_def_t *def, u8 owner, u8 clock) {
    tell_flash(e, clock);
    if (def->ai_p1 == ODD_ATK_LANCE) {
        u8 a = aim_get(e), n = 0;
        i16 x = FIX8_TO_INT(e->x) + 4, y = FIX8_TO_INT(e->y) + 4;
        i8 sx = (i8)(aim_dx[a] * 20), sy = (i8)(aim_dy[a] * 20);
        i16 px = x + sx, py = y + sy;
        /* Dots every 20 px to the room edge (at most six). */
        while (n < 6 && px >= 4 && py >= 4
               && px < (i16)room_world_width - 8
               && py < (i16)room_world_height - 8) {
            ++n;
            px += sx;
            py += sy;
        }
        markers(owner, ODD_FX_DOT, n, x + sx, y + sy, sx, sy, ODD_TILE_DOT,
            (u8)(def->palette & 7), 0);
    }
}

static void odd_attack_fire(entity_t *e, const enemy_def_t *def, u8 owner) {
    i16 cx = FIX8_TO_INT(e->x) + 8, cy = FIX8_TO_INT(e->y) + 8;
    u8 a = aim_get(e), dmg = e->damage, pal = def->palette, k;
    entity_t *s;
    switch (def->ai_p1) {
    case ODD_ATK_SHOCKWAVE:
        shockwave(e, dmg);
        return;
    case ODD_ATK_GLAIVE:
        k = big_shot_spawn(cx, cy, ODD_SHOT_GLAIVE, owner, dmg, pal);
        if (k == 0xFF) return;
        s = &entities[k];
        s->vx = (i8)(aim_dx[a] * 2);
        s->vy = (i8)(aim_dy[a] * 2);
        sfx_play(SFX_FIRE);
        return;
    case ODD_ATK_HOMING_ORB:
        if (big_shot_spawn(cx, cy, ODD_SHOT_ORB, owner, dmg, pal) != 0xFF)
            sfx_play(SFX_PORTAL);
        return;
    case ODD_ATK_SPLIT_BOULDER: {
        /* Lobbed at where the hero stands, 1.5 px/frame (1/32 px units). */
        i16 dx = (i16)player.x + 4 - cx, dy = (i16)player.y + 4 - cy;
        i16 d = iabs(dx) + iabs(dy);
        k = big_shot_spawn(cx, cy, ODD_SHOT_BOULDER, owner, dmg, pal);
        if (k == 0xFF) return;
        s = &entities[k];
        if (d < 1) d = 1;
        s->vx = (i8)(dx * 48 / d);
        s->vy = (i8)(dy * 48 / d);
        sfx_play(SFX_FIRE);
        return;
    }
    case ODD_ATK_LANCE:
        k = big_shot_spawn(cx, cy, ODD_SHOT_LANCE, owner, dmg, pal);
        if (k == 0xFF) return;
        s = &entities[k];
        s->vx = (i8)(aim_dx[a] * 4);
        s->vy = (i8)(aim_dy[a] * 4);
        sfx_play(SFX_DASH);
        return;
    default:   /* ODD_ATK_MINES: laid at the feet */
        if (big_shot_spawn(cx, cy + 4, ODD_SHOT_MINE, owner, dmg, pal) != 0xFF)
            sfx_play(SFX_TICK);
        return;
    }
}

/* ----------------------------------------------- Leap (Cinder Hopper) */
/* PHASE 0 stalk, 1 crouch tell (shadow shows the landing), 2 airborne,
   3 recover. MA/MB = landing tile. The body stays solid in the air: it is
   a heavy thing flying at you, and the shadow already says where. The
   attack fires on landing. */
#define LEAP_AIR 28

static void leap_shadow(entity_t *e, u8 owner) {
    shadow_at(owner, (i16)((u16)MA << 3), (i16)((u16)MB << 3) + 10);
}

static void leap_pick(entity_t *e) {
    i16 ex = FIX8_TO_INT(e->x), ey = FIX8_TO_INT(e->y);
    i16 dx = (i16)player.x - 4 - ex, dy = (i16)player.y - ey;
    u8 tries;
    if (dx > 56) dx = 56; else if (dx < -56) dx = -56;
    if (dy > 48) dy = 48; else if (dy < -48) dy = -48;
    /* Land on the hero's tile if it is clear, else shorten the hop. */
    for (tries = 0; tries < 4; ++tries) {
        i16 tx = (i16)((ex + dx + 4) & ~7), ty = (i16)((ey + dy + 4) & ~7);
        if (body_clear(tx, ty)) {
            MA = (u8)(tx >> 3);
            MB = (u8)(ty >> 3);
            return;
        }
        dx >>= 1;
        dy >>= 1;
    }
    MA = 0xFF;   /* nowhere safe: stay grounded this cycle */
}

static void leap_tick(entity_t *e, const enemy_def_t *def, u8 owner) {
    u8 crouch = tell_ticks(24);
    if (PHASE == 0) {
        /* Stalk: a slow hop-step toward the hero between leaps. */
        if ((TIMER & 3) == 0) {
            i16 ex = FIX8_TO_INT(e->x), ey = FIX8_TO_INT(e->y);
            i8 sx = sgn((i16)player.x - ex), sy = sgn((i16)player.y - ey);
            if (sx && !enemy_try_step(e, sx, 0) && sy) enemy_try_step(e, 0, sy);
            else if (!sx && sy) enemy_try_step(e, 0, sy);
        }
        if (++TIMER >= def->ai_p2) {
            leap_pick(e);
            TIMER = 0;
            if (MA != 0xFF) {
                PHASE = 1;
                atk_begin(e, 0);
            }
        }
        return;
    }
    if (PHASE == 1) {
        atk_tell(e, def, owner, TIMER);
        leap_shadow(e, owner);
        if (++TIMER >= crouch) {
            PHASE = 2;
            TIMER = 0;
            sfx_play(SFX_DASH);
        }
        return;
    }
    if (PHASE == 2) {
        i16 ex = FIX8_TO_INT(e->x), ey = FIX8_TO_INT(e->y);
        i16 tx = (i16)((u16)MA << 3), ty = (i16)((u16)MB << 3);
        u8 left = (u8)(LEAP_AIR - TIMER);
        /* ey carries the arc lift; recover the ground line first. */
        u8 t0 = TIMER, t1 = (u8)(TIMER + 1);
        i16 lift0 = (i16)((t0 * (u8)(LEAP_AIR - t0)) >> 3);
        i16 lift1 = (i16)((t1 * (u8)(LEAP_AIR - t1)) >> 3);
        i16 gy = ey + lift0;
        leap_shadow(e, owner);
        if (left) {
            ex += (tx - ex) / (i16)left;
            gy += (ty - gy) / (i16)left;
        }
        e->x = FIX8(ex);
        e->y = FIX8(gy - lift1);
        if (++TIMER >= LEAP_AIR) {
            e->x = FIX8(tx);
            e->y = FIX8(ty);
            PHASE = 3;
            TIMER = 0;
            /* Re-aim on the ground: the hero moved during the arc. */
            if (def->ai_p1 != ODD_ATK_SHOCKWAVE) aim_set(e, aim_at_hero(e));
            odd_attack_fire(e, def, owner);
        }
        return;
    }
    if (++TIMER >= 20) {
        PHASE = 0;
        TIMER = 0;
    }
}

/* -------------------------------------------- WallHug (Rim Glaive) */
/* Crawls the room rim. PHASE 0 crawl, 1 rear-up tell, 2 waiting for the
   glaive (or a short recovery). FLAGS & F_DIR = counter-clockwise. */

static void rim_step(entity_t *e) {
    i16 x = FIX8_TO_INT(e->x), y = FIX8_TO_INT(e->y);
    i16 xmax = (i16)room_world_width - 24, ymax = (i16)room_world_height - 24;
    i8 dx = 0, dy = 0;
    u8 ccw = FLAGS & F_DIR;
    u8 top = y <= 8, bot = y >= ymax, lft = x <= 8, rgt = x >= xmax;
    if (!(top || bot || lft || rgt)) {
        /* Not on the rim yet: head for the nearest wall. */
        i16 dl = x - 8, dr = xmax - x, dt = y - 8, db = ymax - y;
        i16 m = dl;
        dx = -1;
        if (dr < m) { m = dr; dx = 1; }
        if (dt < m) { m = dt; dx = 0; dy = -1; }
        if (db < m) { dx = 0; dy = 1; }
        if (!enemy_try_step(e, dx, dy)) FLAGS ^= F_DIR;
        return;
    }
    if (!ccw) {           /* clockwise: top ->, right v, bottom <-, left ^ */
        if (top && !rgt) dx = 1;
        else if (rgt && !bot) dy = 1;
        else if (bot && !lft) dx = -1;
        else dy = -1;
    } else {
        if (top && !lft) dx = -1;
        else if (lft && !bot) dy = 1;
        else if (bot && !rgt) dx = 1;
        else dy = -1;
    }
    if (!enemy_try_step(e, dx, dy)) FLAGS ^= F_DIR;   /* obstacle: turn back */
}

/* Throw axis (aim 1..4) when the hero is lined up across the room. */
static u8 rim_aligned(entity_t *e) {
    i16 x = FIX8_TO_INT(e->x), y = FIX8_TO_INT(e->y);
    i16 hx = (i16)player.x, hy = (i16)player.y;
    i16 adx = iabs(hx - x), ady = iabs(hy - y);
    if (y <= 8 && adx < 8 && hy > y) return AIM_DOWN;
    if (y >= (i16)room_world_height - 24 && adx < 8 && hy < y) return AIM_UP;
    if (x <= 8 && ady < 8 && hx > x) return AIM_RIGHT;
    if (x >= (i16)room_world_width - 24 && ady < 8 && hx < x) return AIM_LEFT;
    return 0;
}

static void wall_hug_tick(entity_t *e, const enemy_def_t *def, u8 owner) {
    if (CD < 255) CD++;
    if (PHASE == 0) {
        if (++TIMER & 1) rim_step(e);
        if (CD >= def->ai_p2 && atk_can_fire(def)) {
            u8 ax = rim_aligned(e);
            if (ax) {
                PHASE = 1;
                TIMER = 0;
                atk_begin(e, ax);
            }
        }
        return;
    }
    if (PHASE == 1) {
        atk_tell(e, def, owner, TIMER);
        if (++TIMER >= atk_tell_len(def)) {
            odd_attack_fire(e, def, owner);
            PHASE = 2;
            TIMER = 0;
            CD = 0;
        }
        return;
    }
    /* Hold still while a glaive is out (bounded wait). */
    if (++TIMER >= (def->ai_p1 == ODD_ATK_GLAIVE ? 90 : 24)) {
        PHASE = 0;
        TIMER = 0;
    }
}

/* ------------------------------------------ Figure8 (Hollow Censer) */
/* MA/MB = anchor tile. TIMER drives the lissajous phase. PHASE 1 = tell. */

static void figure8_tick(entity_t *e, const enemy_def_t *def, u8 owner) {
    i16 ex = FIX8_TO_INT(e->x), ey = FIX8_TO_INT(e->y);
    if (CD < 255) CD++;
    if (PHASE == 1) {
        /* Hold still and ring; CD keeps counting past the period. */
        atk_tell(e, def, owner, CD);
        if ((u8)(CD - def->ai_p2) >= atk_tell_len(def)) {
            odd_attack_fire(e, def, owner);
            PHASE = 0;
            CD = 0;
        }
        return;
    }
    TIMER++;
    /* Anchor drift every 128 frames: close in from afar, back off up close. */
    if ((TIMER & 127) == 0) {
        i16 ax = (i16)((u16)MA << 3), ay = (i16)((u16)MB << 3);
        i16 dx = (i16)player.x - ax, dy = (i16)player.y - ay;
        i16 d = iabs(dx) + iabs(dy);
        i8 s = d > 56 ? 1 : d < 32 ? (i8)-1 : 0;
        u8 nx = (u8)(MA + s * sgn(dx)), ny = (u8)(MB + s * sgn(dy));
        u8 wt = (u8)(room_world_width >> 3), ht = (u8)(room_world_height >> 3);
        if (nx >= 5 && nx + 7 <= wt) MA = nx;
        if (ny >= 3 && ny + 5 <= ht) MB = ny;
    }
    {
        u8 a = (u8)((TIMER >> 3) & 31);
        i16 tx = (i16)((u16)MA << 3) + (i16)(((i16)sin32[a] * 28) >> 7);
        i16 ty = (i16)((u16)MB << 3) + (i16)(((i16)sin32[(u8)(a << 1) & 31] * 14) >> 7);
        i8 sx = sgn(tx - ex), sy = sgn(ty - ey);
        if (TIMER & 1) {
            if (sx) enemy_try_step(e, sx, 0);
            if (sy) enemy_try_step(e, 0, sy);
        }
    }
    if (CD >= def->ai_p2 && atk_can_fire(def)) {
        PHASE = 1;
        atk_begin(e, 0);
    }
}

/* ------------------------------------------------ Burrow (Grave Mole) */
/* PHASE 0 surfaced, 1 tell, 2 recover, 3 dig (flash), 4 buried travel,
   5 rumble before surfacing. Buried (ODD_F_HIDE), the body is off-screen
   to every collision, target and draw pass (EF_ON_SCREEN clear); only a
   dirt mound shows. That needs a one-screen room: there the entity pass
   ticks every enemy and the camera-sector visibility refresh never runs.
   A wide scrolling room would freeze a body without EF_ON_SCREEN, so there
   the mole plows the same route above ground, still hittable. */
#define BUR_SURFACE 0
#define BUR_TELL    1
#define BUR_RECOVER 2
#define BUR_DIG     3
#define BUR_UNDER   4
#define BUR_RUMBLE  5

static void burrow_tick(entity_t *e, const enemy_def_t *def, u8 owner) {
    i16 ex = FIX8_TO_INT(e->x), ey = FIX8_TO_INT(e->y);
    TIMER++;
    switch (PHASE) {
    case BUR_SURFACE:
        if (CD < 255) CD++;
        if (CD >= def->ai_p2 && atk_can_fire(def)) {
            PHASE = BUR_TELL;
            TIMER = 0;
            atk_begin(e, 0);
        }
        return;
    case BUR_TELL:
        atk_tell(e, def, owner, TIMER);
        if (TIMER >= atk_tell_len(def)) {
            odd_attack_fire(e, def, owner);
            PHASE = BUR_RECOVER;
            TIMER = 0;
        }
        return;
    case BUR_RECOVER:
        if (TIMER >= 30) { PHASE = BUR_DIG; TIMER = 0; sfx_play(SFX_TICK); }
        return;
    case BUR_DIG:
        tell_flash(e, TIMER);
        if (TIMER >= 16) {
            PHASE = BUR_UNDER;
            TIMER = 0;
            if (room_world_width <= ROOM_VIEW_W_PX
                && room_world_height <= ROOM_VIEW_H_PX) {
                FLAGS |= ODD_F_HIDE;
                e->flags &= (u8)~EF_ON_SCREEN;
            }
            fx_spawn(SPR_FX_IMPACT, 2, ex + 4, ey + 8, 8);
        }
        return;
    case BUR_UNDER: {
        i16 dx = (i16)player.x - 4 - ex, dy = (i16)player.y - 4 - ey;
        i16 dist = iabs(dx) + iabs(dy);
        if (FLAGS & ODD_F_HIDE) e->flags &= (u8)~EF_ON_SCREEN;
        shadow_at(owner, ex, ey + 10);
        if (TIMER & 1) {
            /* Creep toward the hero, but back off inside 24 px: it breaks
               out beside the hero, never under them. */
            i8 sx = sgn(dx), sy = sgn(dy);
            if (dist < 24) { sx = (i8)-sx; sy = (i8)-sy; }
            if (sx) enemy_try_step(e, sx, 0);
            if (sy) enemy_try_step(e, 0, sy);
        }
        /* Surface 24..40 px from the hero; after two seconds anywhere at
           least 24 px off, and after three wherever it is. */
        if ((TIMER >= 30 && dist >= 24 && dist < 40)
            || (TIMER >= 120 && dist >= 24) || TIMER >= 180) {
            PHASE = BUR_RUMBLE;
            TIMER = 0;
            sfx_play(SFX_TICK);
        }
        return;
    }
    default:   /* BUR_RUMBLE: the mound shakes, then the body breaks out */
        if (FLAGS & ODD_F_HIDE) e->flags &= (u8)~EF_ON_SCREEN;
        shadow_at(owner, ex + ((TIMER & 2) ? 1 : -1), ey + 10);
        if (TIMER >= tell_ticks(20)) {
            PHASE = BUR_SURFACE;
            TIMER = 0;
            CD = 0;
            FLAGS &= (u8)~ODD_F_HIDE;
            e->flags |= EF_ON_SCREEN;
            FLASH = 6;
            fx_spawn(SPR_FX_IMPACT, 2, ex + 4, ey + 4, 8);
            sfx_play(SFX_HIT);
        }
        return;
    }
}

/* ------------------------------------------ MirrorHero (Glass Knight) */
/* Walks to the hero's reflection across the room's vertical centre line
   (same row). A reflection that lands within 24 px of the hero is pushed
   32 px away so it never simply chases. PHASE 1 tell, 2 recover.
   MB counts frames pinned against an obstacle; MA is a sidestep timer. */

static void mirror_tick(entity_t *e, const enemy_def_t *def, u8 owner) {
    i16 ex = FIX8_TO_INT(e->x), ey = FIX8_TO_INT(e->y);
    i16 hx = (i16)player.x - 4, hy = (i16)player.y - 4;
    if (CD < 255) CD++;
    if (PHASE == 1) {
        atk_tell(e, def, owner, TIMER);
        if (++TIMER >= atk_tell_len(def)) {
            odd_attack_fire(e, def, owner);
            PHASE = 2;
            TIMER = 0;
            CD = 0;
        }
        return;
    }
    if (PHASE == 2) {
        if (++TIMER >= 24) { PHASE = 0; TIMER = 0; }
        return;
    }
    TIMER++;
    {
        i16 tx = (i16)room_world_width - 16 - hx, ty = hy;
        i16 gap = tx - hx;
        i8 sx, sy;
        if (iabs(gap) < 24) tx = hx + (hx < (i16)(room_world_width >> 1) ? 32 : -32);
        sx = sgn(tx - ex);
        sy = sgn(ty - ey);
        if (MA) {
            /* Sidestep round an obstacle: perpendicular to the blocked
               axis (F_SIDE_Y), turning back at a second wall. */
            i8 d = (FLAGS & F_DIR) ? (i8)-1 : 1;
            MA--;
            if (FLAGS & F_SIDE_Y) {
                if (!enemy_try_step(e, 0, d)) FLAGS ^= F_DIR;
                if (sx) enemy_try_step(e, sx, 0);
            } else {
                if (!enemy_try_step(e, d, 0)) FLAGS ^= F_DIR;
                if (sy) enemy_try_step(e, 0, sy);
            }
        } else if ((TIMER & 1) || iabs(tx - ex) + iabs(ty - ey) > 16) {
            /* Full speed while far off the mark, half speed near it. */
            u8 bx = sx && !enemy_try_step(e, sx, 0);
            u8 by = sy && !enemy_try_step(e, 0, sy);
            if ((bx || !sx) && (by || !sy) && (sx || sy)) {
                /* Pinned against something for 12 frames: go round. */
                if (++MB >= 12) {
                    MB = 0;
                    MA = 24;
                    if (bx) FLAGS |= F_SIDE_Y;
                    else FLAGS &= (u8)~F_SIDE_Y;
                }
            } else MB = 0;
        }
    }
    /* Strike when the hero is in its row or column. */
    if (CD >= def->ai_p2 && atk_can_fire(def)
        && (iabs(hy - ey) < 10 || iabs(hx - ex) < 10)) {
        PHASE = 1;
        TIMER = 0;
        atk_begin(e, 0);
    }
}

/* ------------------------------------------- SineDrift (Rune Weaver) */
/* Crosses the room along a lane (row MB), bobbing +-12 px on a sine,
   turning at walls. The lane creeps a tile toward the hero's row every
   128 frames. PHASE 1 = hover tell. */

static void sine_tick(entity_t *e, const enemy_def_t *def, u8 owner) {
    i16 ex = FIX8_TO_INT(e->x), ey = FIX8_TO_INT(e->y);
    if (CD < 255) CD++;
    if (PHASE == 1) {
        atk_tell(e, def, owner, TIMER);
        if (++TIMER >= atk_tell_len(def)) {
            odd_attack_fire(e, def, owner);
            PHASE = 0;
            TIMER = 0;
            CD = 0;
        }
        return;
    }
    MA++;
    if ((MA & 127) == 0) {
        i8 s = sgn((i16)player.y - ((i16)MB << 3));
        u8 ny = (u8)(MB + s), ht = (u8)(room_world_height >> 3);
        if (ny >= 3 && ny + 5 <= ht) MB = ny;
    }
    if (MA & 1) {
        i8 dx = (FLAGS & F_DIR) ? (i8)-1 : 1;
        if (!enemy_try_step(e, dx, 0)
            || (dx < 0 && ex <= 10)
            || (dx > 0 && ex >= (i16)room_world_width - 26)) FLAGS ^= F_DIR;
    }
    {
        i16 ty = ((i16)MB << 3)
            + (i16)(((i16)sin32[(u8)(MA >> 2) & 31] * 12) >> 7);
        i8 sy = sgn(ty - ey);
        if (sy) enemy_try_step(e, 0, sy);
    }
    if (CD >= def->ai_p2 && atk_can_fire(def)) {
        PHASE = 1;
        TIMER = 0;
        atk_begin(e, 0);
    }
}

/* ------------------------------------------------------- dispatcher */

void odd_monster_update(entity_t *e, const enemy_def_t *def) BANKED {
    u8 owner;
    /* Bank-1 art: keep the bank bit through alpha/status repaints. */
    e->palette |= ODD_BODY_BANK;
    owner = slot_of(e);
    if (!(FLAGS & F_INIT)) {
        FLAGS = (u8)(F_INIT | (rng_next_u8() & F_DIR));
        PHASE = 0;
        TIMER = 0;
        CD = 0;
        MA = 0;
        if (def->ai_p0 == ODD_MOVE_FIGURE8) {
            MA = (u8)((FIX8_TO_INT(e->x) + 4) >> 3);
            MB = (u8)((FIX8_TO_INT(e->y) + 4) >> 3);
        } else if (def->ai_p0 == ODD_MOVE_SINE_DRIFT) {
            MB = (u8)((FIX8_TO_INT(e->y) + 4) >> 3);
        }
    }
    /* Two-frame body; the tell holds frame B. */
    e->sprite_tile = (u8)(def->sprite_set
        + ((PHASE == 1 || ((entity_anim_counter >> 4) & 1)) ? 4 : 0));
    /* The Hue Mimic picks its own frame and colour (hue_mimic.c). */
    if (e->ai_data[0] == ENEMY_HUE_MIMIC) hue_mimic_tick(e, def->ai_p2);
    switch (def->ai_p0) {
        case ODD_MOVE_LEAP:        leap_tick(e, def, owner);     break;
        case ODD_MOVE_WALL_HUG:    wall_hug_tick(e, def, owner); break;
        case ODD_MOVE_BURROW:      burrow_tick(e, def, owner);   break;
        case ODD_MOVE_MIRROR_HERO: mirror_tick(e, def, owner);   break;
        case ODD_MOVE_SINE_DRIFT:  sine_tick(e, def, owner);     break;
        default:                   figure8_tick(e, def, owner);  break;
    }
}

/* ------------------------------------------------------- big shots */

static void orb_take_player_hits(entity_t *s) {
    u8 i;
    i16 sx = FIX8_TO_INT(s->x), sy = FIX8_TO_INT(s->y);
    if (s->ai_data[7]) { s->ai_data[7]--; return; }
    for (i = 0; i < MAX_ENTITIES; ++i) {
        entity_t *p = &entities[i];
        i16 px, py;
        if (!(p->flags & EF_ACTIVE) || p->type != ENT_PROJECTILE
            || !(p->flags & EF_PLAYER_PROJ)) continue;
        px = FIX8_TO_INT(p->x);
        py = FIX8_TO_INT(p->y);
        if (px + (i16)(p->hitbox >> 4) <= sx || sx + 12 <= px
            || py + (i16)(p->hitbox & 15) <= sy || sy + 12 <= py) continue;
        s->ai_data[7] = 8;
        sfx_play(SFX_HIT);
        /* Plain shots are spent; blades, beams and tools keep going. */
        if (p->ai_data[6] == 0) entity_kill(i);
        if (s->hp > 1) { s->hp--; return; }
        s->hp = 0;
        return;
    }
}

/* 1/32 px velocity: whole pixels move, the remainder accumulates. */
static void sub_px_move(entity_t *e, i16 *x, i16 *y) {
    i16 ax = (i16)e->ai_data[3] + e->vx;
    i16 ay = (i16)e->ai_data[4] + e->vy;
    *x += ax >> 5;
    *y += ay >> 5;
    e->ai_data[3] = (u8)(ax & 31);
    e->ai_data[4] = (u8)(ay & 31);
}

static u8 shot_blocked(i16 x, i16 y) {
    return x < 4 || y < 4
        || x > (i16)room_world_width - 16 || y > (i16)room_world_height - 16
        || !room_tile_walkable(room_tile_at_px(x + 6, y + 6));
}

/* Burst into four 8x8 shots (diagonal shards or a cardinal cross). */
static void shot_burst(entity_t *e, u8 idx, i16 x, i16 y, u8 diagonal) {
    u8 d;
    for (d = 0; d < 4; ++d) {
        i8 vx, vy;
        if (diagonal) {
            vx = (d & 1) ? 1 : -1;
            vy = (d & 2) ? 1 : -1;
        } else {
            vx = aim_dx[d + 1];
            vy = aim_dy[d + 1];
        }
        projectile_spawn_enemy_v(x + 2, y + 2, (i8)(vx * 2), (i8)(vy * 2),
            e->damage);
    }
    fx_spawn(SPR_FX_IMPACT, 4, x + 2, y + 2, 10);
    sfx_play(SFX_HIT);
    entity_kill(idx);
}

void odd_shot_update(entity_t *e, u8 idx) BANKED {
    i16 x = FIX8_TO_INT(e->x), y = FIX8_TO_INT(e->y);
    u8 kind = e->ai_data[0];
    e->ai_data[1]++;
    if (kind == ODD_SHOT_ORB) {
        /* Slow homing: velocity in 1/32 px, steer one unit per frame. */
        i16 dx = (i16)player.x + 2 - x, dy = (i16)player.y + 4 - y;
        i8 vx = e->vx, vy = e->vy;
        if (dx > 0 && vx < 24) vx++; else if (dx < 0 && vx > -24) vx--;
        if (dy > 0 && vy < 24) vy++; else if (dy < 0 && vy > -24) vy--;
        e->vx = vx;
        e->vy = vy;
        sub_px_move(e, &x, &y);
        orb_take_player_hits(e);
        if (!e->hp || x < 0 || y < 0
            || x > (i16)room_world_width - 8 || y > (i16)room_world_height - 8) {
            fx_spawn(SPR_FX_IMPACT, 6, x + 2, y + 2, 10);
            entity_kill(idx);
            return;
        }
    } else if (kind == ODD_SHOT_BOULDER) {
        /* Rolls at the hero's old spot; a wall or ~0.9 s bursts it. */
        i16 nx = x, ny = y;
        sub_px_move(e, &nx, &ny);
        if (e->ai_data[1] >= 54 || shot_blocked(nx, ny)) {
            shot_burst(e, idx, x, y, 1);
            return;
        }
        x = nx;
        y = ny;
    } else if (kind == ODD_SHOT_LANCE) {
        x += e->vx;
        y += e->vy;
        if (shot_blocked(x, y)) {
            fx_spawn(SPR_FX_IMPACT, 5, x + 2, y + 2, 8);
            entity_kill(idx);
            return;
        }
    } else if (kind == ODD_SHOT_MINE) {
        /* Arms in place (blinking from frame 50), bursts at 90. */
        if (e->ai_data[1] >= 90) {
            shot_burst(e, idx, x, y, 0);
            return;
        }
    } else {
        /* Glaive: out along its lane, a short hover, then home on the
           thrower. A wall or 40 frames of flight turns it around. The
           blade dies with its thrower on either leg. */
        entity_t *o = &entities[e->ai_data[2] < MAX_ENTITIES
            ? e->ai_data[2] : 0];
        if (!(o->flags & EF_ACTIVE) || o->type != ENT_ENEMY
            || o->ai_data[0] < ENEMY_CINDER_HOPPER) {
            fx_spawn(SPR_FX_IMPACT, 3, x + 2, y + 2, 8);
            entity_kill(idx);
            return;
        }
        if (e->state == 0) {
            i16 nx = x + e->vx, ny = y + e->vy;
            if (e->ai_data[1] >= 40 || shot_blocked(nx, ny)) {
                e->state = 1;
                e->ai_data[1] = 0;
            } else {
                x = nx;
                y = ny;
            }
        } else if (e->ai_data[1] > 6) {
            i16 ox, oy;
            ox = FIX8_TO_INT(o->x) + 2;
            oy = FIX8_TO_INT(o->y) + 2;
            x += sgn(ox - x) * 2;
            y += sgn(oy - y) * 2;
            if (iabs(ox - x) < 4 && iabs(oy - y) < 4) {
                entity_kill(idx);
                return;
            }
        }
        e->sprite_tile = (u8)(ODD_TILE_GLAIVE + ((e->ai_data[1] >> 2) & 1));
    }
    e->x = FIX8(x);
    e->y = FIX8(y);
}

/* Screen x/y of the 12x12 box; the picture is 16x16 around it. */
u8 odd_shot_draw(entity_t *e, u8 oam, u8 x, u8 y) BANKED {
    OAM_item_t *it;
    /* Oath repaints (sun turn) write a bare palette: keep bank 1. */
    u8 t = e->sprite_tile, p = (u8)(e->palette | ODD_BODY_BANK);
    u8 kind = e->ai_data[0];
    u8 x0 = (u8)(x - 2), y0 = (u8)(y - 2), x1 = (u8)(x + 6), y1 = (u8)(y + 6);
    u8 t0, t1, t2, t3, p0, p1, p2, p3;
    if (oam + 4 > entity_oam_cap) return oam;
    it = &shadow_OAM[oam];
    if ((kind == ODD_SHOT_ORB && (e->ai_data[7] & 2))
        || (kind == ODD_SHOT_MINE && e->ai_data[1] >= 50
            && (e->ai_data[1] & 4))) {
        it[0].y = it[1].y = it[2].y = it[3].y = 0;
        return (u8)(oam + 4);
    }
    if (kind == ODD_SHOT_ORB) {
        t0 = t; t1 = (u8)(t + 1); t2 = (u8)(t + 2); t3 = (u8)(t + 3);
        p0 = p1 = p2 = p3 = p;
    } else if (kind == ODD_SHOT_LANCE) {
        if (e->vx) {
            /* Pointing right: 247 | 248 over their flip-Y copies. */
            u8 l = ODD_TILE_LANCE_H, r = (u8)(ODD_TILE_LANCE_H + 1);
            u8 f = 0;
            if (e->vx < 0) { l = r; r = ODD_TILE_LANCE_H; f = S_FLIPX; }
            t0 = t2 = l; t1 = t3 = r;
            p0 = p1 = (u8)(p | f);
            p2 = p3 = (u8)(p | f | S_FLIPY);
        } else {
            /* Pointing down: 249 over 250, mirrored into the right half. */
            u8 u = ODD_TILE_LANCE_V, d = (u8)(ODD_TILE_LANCE_V + 1);
            u8 f = 0;
            if (e->vy < 0) { u = d; d = ODD_TILE_LANCE_V; f = S_FLIPY; }
            t0 = t1 = u; t2 = t3 = d;
            p0 = p2 = (u8)(p | f);
            p1 = p3 = (u8)(p | f | S_FLIPX);
        }
    } else {
        /* One quadrant, mirrored into a four-way disc. */
        t0 = t1 = t2 = t3 = t;
        p0 = p;
        p1 = (u8)(p | S_FLIPX);
        p2 = (u8)(p | S_FLIPY);
        p3 = (u8)(p | S_FLIPX | S_FLIPY);
    }
    it->y = y0; it->x = x0; it->tile = t0; it->prop = p0; ++it;
    it->y = y0; it->x = x1; it->tile = t1; it->prop = p1; ++it;
    it->y = y1; it->x = x0; it->tile = t2; it->prop = p2; ++it;
    it->y = y1; it->x = x1; it->tile = t3; it->prop = p3;
    return (u8)(oam + 4);
}

/* ------------------------------------------------------ room setup */

static u8 is_odd(u8 id) {
    return id >= ENEMY_CINDER_HOPPER && id < N_ENEMIES;
}

/* Turn an over-cap body into the room's themed species: same slot,
   position, alpha flag and stage HP/damage bonuses, no RNG. The themed
   primary already passed the director's fill filter, so it needs no
   specialist setup; without a usable one the body is dropped. */
static void become_themed(u8 slot) {
    entity_t *e = &entities[slot];
    u8 to = room_roster_primary;
    enemy_def_t was, def;
    u8 dmg_bonus;
    if (to >= ENEMY_FACET_RAM) {
        u8 alpha = e->flags & EF_ALPHA;
        entity_kill(slot);
        if (alpha) enemy_pack_promote_heir();
        return;
    }
    enemy_load_def(e->ai_data[0], &was);
    enemy_load_def(to, &def);
    dmg_bonus = (u8)(e->damage - was.stats.damage);
    memset(&e->ai_data[1], 0, 6);
    e->ai_data[0] = to;
    e->sprite_tile = def.sprite_set;
    if (!(e->flags & (EF_ELITE | EF_ALPHA))) e->palette = def.palette;
    else e->palette &= (u8)~ODD_BODY_BANK;
    e->hp = enemy_curve_retheme_hp(e->hp, was.stats.hp, def.stats.hp);
    e->damage = (u8)(def.stats.damage + dmg_bonus);
    e->hitbox = (to == ENEMY_FLUTTERBAT) ? (u8)0xAA
        : (to == ENEMY_CINDER_MAW) ? (u8)0x8D
        : (to == ENEMY_STONE_SENTINEL || to == ENEMY_ORC
            || to == ENEMY_BOMBER || to == ENEMY_WARLOCK) ? (u8)0xDD
        : (u8)((6 << 4) | 6);
}

/* At most two of each odd species per room: they are set-piece bodies with
   16x16 shots, and a one-species brood would be a wall of big projectiles. */
void odd_monsters_post_spawn(void) BANKED {
    u8 i, id, n[N_ENEMIES - ENEMY_CINDER_HOPPER];
    memset(n, 0, sizeof(n));
    for (i = 0; i < MAX_ENTITIES; ++i) {
        entity_t *e = &entities[i];
        if (!(e->flags & EF_ACTIVE) || e->type != ENT_ENEMY) continue;
        id = e->ai_data[0];
        if (id < ENEMY_CINDER_HOPPER || id >= N_ENEMIES) continue;
        if (++n[id - ENEMY_CINDER_HOPPER] > 2) become_themed(i);
        else if (i == room_encounter_target && room_return_echo_kind >= 4) {
            /* The return champion is drawn as a 24x24 cloak from bank-0
               art and keeps its HP gate in ai_data[6]: give it a plain
               body, keeping the champion HP, hitbox and gate. */
            u8 hp = e->hp, hb = e->hitbox;
            become_themed(i);
            if (e->flags & EF_ACTIVE) {
                e->hp = hp;
                e->hitbox = hb;
                e->ai_data[6] = hp;
            }
        }
    }
    // Mid-sized litter runs after the caps, so it counts the room as it
    // will play. Chained here to keep bank 18 (riftwild_den.c) clear.
    mid_litter_post_spawn();
    hue_mimic_room_enter();
}

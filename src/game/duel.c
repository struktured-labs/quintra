#pragma bank 72   /* pinned: banks 1-63 are full (CLAUDE.md) */
// The Solmar duel (#1915). See duel.h.
#include <gb/gb.h>
#include <gb/cgb.h>

#include "audio/sfx.h"
#include "core/rng.h"
#include "core/types.h"
#include "content.h"
#include "game/boss_arena.h"
#include "game/duel.h"
#include "game/duel_art.h"
#include "game/enemy_ai.h"
#include "game/entity.h"
#include "game/fight_relief.h"
#include "game/hexa_boss.h"
#include "game/hexa_fall.h"
#include "game/player.h"
#include "game/procgen.h"
#include "game/projectile.h"
#include "game/room.h"
#include "game/run_state.h"
#include "render/large_boss.h"
#include "render/palette.h"
#include "render/solmar_art.h"
#include "render/tiles.h"

#define EASY RUN_IS_EASY()

u8 duel_pending, duel_on;
u8 duel_state, duel_t, duel_face, duel_x, duel_y, duel_hits;
static u8 step_acc, dash_cd, taken;   // taken: hits since his last attack
static i8 dash_dx, dash_dy;
static u8 circle;                     // which way round the hero he walks
static u8 lit;                        // blink after a hit

// The arena: 20x17, walls all round. He keeps his 16x16 inside them.
#define X_MIN    8
#define X_MAX  136
#define Y_MIN    6
#define Y_MAX  112

// OBJ bank 1. 40..85: his poses; 86..: the blade and the dots of its reach.
#define T_BODY   40
#define T_IDLE(v)   ((u8)(T_BODY + (v) * 12u))       // v 0 front, 1 side, 2 back
#define T_HURT   (T_BODY + 36)
#define T_BLADE  (T_BODY + 40)                       // up 2, across 2, slant 4
#define T_DOT    (T_BODY + 48)
#define PAL_RIVAL 7
#define PAL_BLADE 0
// BG bank 1, the seal's 64 tiles: 62..125. The HUD's B box has 126 and 127.
#define T_SEAL   62
#define SEAL_X    6
#define SEAL_Y    4

// ------------------------------------------------------------ the run

void duel_run_init(void) BANKED {
    duel_on = duel_pending;
    duel_pending = 0;
}

// Pale violet stone; the heroes and both rivals stand out on it.
static const u16 floor_pal[4] = {
    BGR555(13, 11, 17), BGR555(19, 17, 22), BGR555(22, 20, 24), BGR555(26, 24, 28)
};
static const u16 dawn_pal[4] = {
    BGR555(13, 11, 17), BGR555(26, 17, 6), BGR555(22, 20, 24), BGR555(29, 22, 9)
};
static const u16 dusk_pal[4] = {
    BGR555(13, 11, 17), BGR555(9, 5, 16), BGR555(22, 20, 24), BGR555(12, 8, 21)
};
static const u16 rival_dawn[4] = SOLMAR_OBJ_PALETTE;
static const u16 rival_dusk[4] = {
    BGR555(0, 0, 0), BGR555(11, 6, 21), BGR555(3, 1, 8), BGR555(31, 22, 6)
};

static void art_load(void) {
    solmar_rival_load(T_BODY);
    VBK_REG = 1;
    set_sprite_data(T_BLADE, 9, duel_blade_art);
    VBK_REG = 0;
    // His dusk twin when the hero is Solmar himself.
    palette_obj_load(PAL_RIVAL, PLAYER_IS_SOLMAR ? rival_dusk : rival_dawn);
}

void duel_room_enter(void) BANKED {
    u8 x, y, idx;
    entity_t *e;
    room_world_width = ROOM_W << 3;
    room_world_height = ROOM_H << 3;
    room_camera_x = room_camera_y = 0;
    room_bg_origin_x = room_bg_origin_y = 0;
    hexa_fall_t = 0;
    procgen_current_room_is_boss = 1;
    procgen_current_room_is_large = 0;
    ARENA_ON = ARENA_BODY = 0;
    ARENA_CUE(0)[2] = ARENA_CUE(1)[2] = 0;
    room_district_label_ticks = 0;
    room_label_phase = 0;
    room_pending_directive = 0;
    serpent_tail_active = 0;
    cinder_pack_active = 0;
    room_combat_sealed = 0;
    // Past the ninth boss, as Hexa's sanctum: no stage's own arena rules.
    run_state.bosses_beaten = BOSSES_TO_WIN;
    entity_init_room();
    for (y = 0; y < ROOM_H; ++y)
        for (x = 0; x < ROOM_W; ++x)
            room_tilemap[y][x] = (!x || !y || x == ROOM_W - 1 || y == ROOM_H - 1)
                ? BGT_WALL : BGT_FLOOR;
    player.x = 40;
    player.y = 60;
    player.facing = FACE_E;
    player.iframes = 45;
    duel_x = 104;
    duel_y = 60;
    duel_face = 3;
    duel_state = DU_BOW;
    duel_t = DUEL_BOW_TICKS;
    duel_hits = EASY ? DUEL_HITS / 2 : DUEL_HITS;
    step_acc = dash_cd = taken = lit = 0;
    circle = rng_next_u8() & 1;
    idx = enemy_spawn(ENEMY_STONE_SENTINEL, 13, 7);
    if (idx == 0xFF) idx = entity_spawn(ENT_ENEMY);
    if (idx == 0xFF) return;
    large_boss_index = idx;
    e = &entities[idx];
    e->type = ENT_ENEMY;
    e->flags |= EF_ON_SCREEN | EF_ACTIVE | EF_ALIVE;
    e->x = duel_x;
    e->y = duel_y;
    e->vx = e->vy = 0;
    e->damage = 1;
    e->hitbox = 0xCC;
    e->palette = PAL_RIVAL;
    for (x = 0; x < 8; ++x) e->ai_data[x] = 0;
    e->ai_data[0] = ENEMY_STONE_SENTINEL;
    e->ai_data[2] = DUEL_SKIN;
    e->ai_data[3] = 1;
    e->hp = e->ai_data[6] = (u8)(duel_hits * DUEL_HP_UNIT);
    art_load();
}

// The seal in the middle of the floor: half dawn, half dusk. Ink only: the
// tilemap below stays plain floor.
void duel_stamp(void) BANKED {
    u8 x, y, t, a;
    palette_bg_load(BGPAL_FLOOR, floor_pal);
    palette_bg_load(BGPAL_CRYSTAL, dawn_pal);
    palette_bg_load(BGPAL_DOOR, dusk_pal);
    VBK_REG = 1;
    set_bkg_data(T_SEAL, 64, duel_seal_art);
    VBK_REG = 0;
    for (y = 0; y < 8; ++y)
        for (x = 0; x < 8; ++x) {
            t = (u8)(T_SEAL + (y << 3) + x);
            a = (u8)(0x08 | (x < 4 ? BGPAL_CRYSTAL : BGPAL_DOOR));
            set_bkg_tiles((u8)(SEAL_X + x), (u8)(SEAL_Y + y), 1, 1, &t);
            VBK_REG = 1;
            set_bkg_tiles((u8)(SEAL_X + x), (u8)(SEAL_Y + y), 1, 1, &a);
            VBK_REG = 0;
        }
    art_load();                          // the Pack writes over OBJ tiles too
}

// ------------------------------------------------------------ small ones

static u8 apart(u8 a, u8 b) { return a > b ? (u8)(a - b) : (u8)(b - a); }

static void go(u8 state, u8 ticks) {
    duel_state = state;
    duel_t = ticks;
}

static void step(i8 dx, i8 dy) {
    u8 x = (u8)(duel_x + dx), y = (u8)(duel_y + dy);
    if (x >= X_MIN && x <= X_MAX) duel_x = x;
    if (y >= Y_MIN && y <= Y_MAX) duel_y = y;
}

static void face_hero(void) {
    u8 ax = apart(duel_x, (u8)player.x), ay = apart(duel_y, (u8)player.y);
    if (ax >= ay) duel_face = (u8)player.x > duel_x ? 1 : 3;
    else duel_face = (u8)player.y > duel_y ? 2 : 0;
}

static void hurt(u8 cost) {
    if (player.iframes || player.shield_timer) return;
    if (EASY) cost = 1;
    player.hp = player.hp > cost ? (u8)(player.hp - cost) : 0;
    player.iframes = 50;
    fight_hurt_feedback(cost, SFX_HURT);
    room_shake(1, 6);
}

static void start_dash(i8 dx, i8 dy) {
    dash_dx = dx;
    dash_dy = dy;
    dash_cd = DUEL_DASH_CD;
    go(DU_DASH, 6);
    sfx_play(SFX_DASH);
    fx_spawn(SPR_FX_IMPACT, 6, (i16)duel_x + 4, (i16)duel_y + 7, 5);
}

// Every shot in the air, his and the hero's: the fight is over.
static void quiet(void) {
    u8 i;
    entity_t *o = entities;
    for (i = 0; i < MAX_ENTITIES; ++i, ++o)
        if (o->type == ENT_PROJECTILE && (o->flags & EF_ACTIVE)) entity_kill(i);
}

// ------------------------------------------------------------ hits

// `n` clean hits at once. Past DUEL_HIT_CAP between two of his attacks they
// clink: no kit melts him.
static u8 lose(u8 n) {
    u8 room = (u8)(DUEL_HIT_CAP - taken);
    if (duel_state == DU_BOW || duel_state == DU_FALL || !room) {
        sfx_play(SFX_TICK);
        return 0;
    }
    if (n > room) n = room;
    taken = (u8)(taken + n);
    duel_hits = duel_hits > n ? (u8)(duel_hits - n) : 0;
    lit = 12;
    sfx_play_boss_hit();
    if (!duel_hits) {
        go(DU_FALL, 180);
        sfx_play(SFX_CLEAR);
        quiet();
    }
    return 1;
}

static void clash(void) {
    i8 dx = (u8)player.x > duel_x ? -1 : 1, k;
    fx_spawn(SPR_FX_IMPACT, 5, ((i16)player.x + duel_x) / 2 + 4, ((i16)player.y + duel_y) / 2 + 4, 12);
    sfx_play(SFX_WEAK);
    room_shake(1, 8);
    // Both step back 10 px, out of each other's reach; nobody is hurt.
    for (k = 0; k < 10; ++k) {
        step(dx, 0);
        if (room_player_step_allowed(player.x - dx, player.y)) player.x -= dx;
    }
    if (player.iframes < 24) player.iframes = 24;
    go(DU_CLASH, DUEL_REST);
}

static u8 blade_is_out(void) {
    return duel_state == DU_SWING
        || (duel_state == DU_RAISE && duel_t <= DUEL_CLASH_LATE);
}

u8 duel_shot(entity_t *shot, u8 i) BANKED {
    i16 sx = FIX8_TO_INT(shot->x), sy = FIX8_TO_INT(shot->y);
    u8 w = shot->hitbox >> 4, h = shot->hitbox & 15;
    if (sx + w <= (i16)duel_x + 2 || sx >= (i16)duel_x + 14
        || sy + h <= (i16)duel_y + 2 || sy >= (i16)duel_y + 15) return 0;
    if (lit) return 0;                   // one blade, one hit
    if (blade_is_out()) clash();
    else lose(1);
    // A blade in the hand stays; anything thrown is spent on him.
    if (PROJ_IS_WOLFKIN_BLADE(shot)) return 0;
    entity_kill(i);
    return 2;
}

// ------------------------------------------------------------ his turn

static u8 sword_reaches(void) {
    i16 dx = (i16)(u8)player.x - duel_x, dy = (i16)(u8)player.y - duel_y;
    // In front of him only: behind his back is safe.
    if (duel_face == 0 ? dy > 4 : duel_face == 2 ? dy < -4
        : duel_face == 1 ? dx < -4 : dx > 4) return 0;
    return (u16)(dx * dx + dy * dy) < (u16)DUEL_REACH * DUEL_REACH;
}

static void walk(void) {
    u8 hx = (u8)player.x, hy = (u8)player.y;
    u8 ax = apart(duel_x, hx), ay = apart(duel_y, hy);
    i8 tx = hx > duel_x ? 1 : hx < duel_x ? -1 : 0;
    i8 ty = hy > duel_y ? 1 : hy < duel_y ? -1 : 0;
    face_hero();
    if (dash_cd) --dash_cd;
    if (duel_t) --duel_t;
    // Close enough and rested: the sword.
    if (!duel_t && ax < 24 && ay < 24) {
        taken = 0;
        go(DU_RAISE, EASY ? DUEL_RAISE_EASY : DUEL_RAISE);
        sfx_play(SFX_TICK);
        return;
    }
    // Far off he dashes in, as a hero would.
    if (!duel_t && !dash_cd && (ax > 48 || ay > 48)) {
        start_dash(ax > 12 ? tx : 0, ay > 12 ? ty : 0);
        return;
    }
    // The heroes' step: SPD 5 is one pixel a tick.
    step_acc += 4;
    if (step_acc < 5) return;
    step_acc -= 5;
    if (duel_t) {
        // Not yet: round the hero at arm's length.
        if (ax + ay < 36u) { step(-tx, -ty); return; }
        if (ax >= ay) step(ax > 52 ? tx : 0, circle ? 1 : -1);
        else step(circle ? 1 : -1, ay > 52 ? ty : 0);
        if (duel_y <= Y_MIN || duel_y >= Y_MAX || duel_x <= X_MIN || duel_x >= X_MAX) circle ^= 1;
        return;
    }
    step(ax > 4 ? tx : 0, ay > 4 ? ty : 0);
}

void duel_tick(entity_t *core) BANKED {
    u8 k, n;
    // A blast or a status took health past duel_shot: whole hits of it.
    n = (u8)(duel_hits * DUEL_HP_UNIT);
    if (core->hp < n && duel_hits && !lit) lose((u8)(n - core->hp) > 16u ? 2 : 1);
    if (lit) --lit;
    switch (duel_state) {
    case DU_BOW:
        player.iframes = 2;
        face_hero();
        if (!--duel_t) go(DU_WALK, 40);
        break;
    case DU_WALK:
        walk();
        break;
    case DU_DASH:
        n = duel_t == 6 ? (dash_dx && dash_dy ? 4 : 5) : (dash_dx && dash_dy ? 2 : 3);
        for (k = 0; k < n; ++k) step(dash_dx, dash_dy);
        if (!--duel_t) go(DU_WALK, 12);
        break;
    case DU_RAISE:
        if (--duel_t) break;
        go(DU_SWING, DUEL_SWING_TICKS);
        sfx_play(SFX_HIT);
        break;
    case DU_SWING:
        if (sword_reaches()) hurt(DUEL_HURT);
        if (!--duel_t) go(DU_REST, DUEL_REST);
        break;
    case DU_REST:
    case DU_CLASH:
        if (--duel_t) break;
        circle ^= 1;
        go(DU_WALK, (u8)(40 + (rng_next_u8() & 31)));
        break;
    default:                             // beaten: he bows, then the title
        player.iframes = 2;
        if (duel_t && !--duel_t) death_timer = 2;    // room.c: off to the title
        break;
    }
    core->x = duel_x;
    core->y = duel_y;
    core->hp = (u8)(duel_hits ? duel_hits * DUEL_HP_UNIT : 1);
}

// ------------------------------------------------------------ the picture

static u8 put(u8 oam, u8 x, u8 y, u8 tile, u8 prop) {
    if (oam >= 40) return oam;
    set_sprite_tile(oam, tile);
    set_sprite_prop(oam, (u8)(prop | 0x08));
    move_sprite(oam, (u8)(x + 8), (u8)(y + 16));
    return (u8)(oam + 1);
}

// The reach, seven dots on a half circle, for each facing.
static const i8 arc[7][2] = {
    { 0, -28 }, { 14, -24 }, { 24, -14 }, { 28, 0 }, { 24, 14 }, { 14, 24 }, { 0, 28 }
};

static u8 reach_draw(u8 oam) {
    u8 k;
    i8 ax, ay, x, y;
    for (k = 0; k < 7; ++k) {
        ax = arc[k][0];
        ay = arc[k][1];
        x = duel_face == 1 ? ax : duel_face == 3 ? (i8)-ax : ay;
        y = duel_face == 2 ? ax : duel_face == 0 ? (i8)-ax : ay;
        oam = put(oam, (u8)(duel_x + 4 + x), (u8)(duel_y + 4 + y), T_DOT, 4);
    }
    return oam;
}

static u8 blade_draw(u8 oam) {
    u8 west = duel_face == 3, p = west ? S_FLIPX : 0;
    u8 x, y;
    if (duel_state == DU_RAISE) {
        // Up over his head; it shakes as it is about to fall.
        x = (u8)(duel_x + (west ? 1 : 7) + (duel_t <= DUEL_CLASH_LATE ? (duel_t & 1) : 0));
        oam = put(oam, x, (u8)(duel_y - 13), T_BLADE, p);
        return put(oam, x, (u8)(duel_y - 5), (u8)(T_BLADE + 1), p);
    }
    if (duel_face == 0 || duel_face == 2) {
        y = duel_face ? (u8)(duel_y + 13) : (u8)(duel_y - 13);
        p = duel_face ? S_FLIPY : 0;
        oam = put(oam, (u8)(duel_x + 4), y, (u8)(T_BLADE + (duel_face ? 1 : 0)), p);
        return put(oam, (u8)(duel_x + 4), (u8)(y + 8), (u8)(T_BLADE + (duel_face ? 0 : 1)), p);
    }
    if (duel_t > DUEL_SWING_TICKS - 4) {  // on its way down
        x = west ? (u8)(duel_x - 11) : (u8)(duel_x + 11);
        y = (u8)(duel_y - 6);
        oam = put(oam, (u8)(x + (west ? 8 : 0)), y, (u8)(T_BLADE + 4), p);
        oam = put(oam, (u8)(x + (west ? 0 : 8)), y, (u8)(T_BLADE + 5), p);
        oam = put(oam, (u8)(x + (west ? 8 : 0)), (u8)(y + 8), (u8)(T_BLADE + 6), p);
        return put(oam, (u8)(x + (west ? 0 : 8)), (u8)(y + 8), (u8)(T_BLADE + 7), p);
    }
    x = west ? (u8)(duel_x - 15) : (u8)(duel_x + 13);
    oam = put(oam, (u8)(x + (west ? 8 : 0)), (u8)(duel_y + 5), (u8)(T_BLADE + 2), p);
    return put(oam, (u8)(x + (west ? 0 : 8)), (u8)(duel_y + 5), (u8)(T_BLADE + 3), p);
}

u8 duel_draw(u8 oam) BANKED {
    u8 view = duel_face == 0 ? 2 : duel_face == 2 ? 0 : 1;
    // The art's side view faces right.
    u8 flip = duel_face == 3 ? S_FLIPX : 0;
    u8 t = T_IDLE(view), y = duel_y, c;
    if (duel_state == DU_WALK) t += (entity_anim_counter & 8) ? 4 : 8;
    else if (duel_state == DU_DASH) t += 4;
    else if (duel_state == DU_FALL) { t = T_HURT; flip = 0; }
    else if (duel_state == DU_REST || duel_state == DU_CLASH) y += (duel_t >> 3) & 1;   // he pants
    else if (duel_state == DU_BOW && duel_t > 30 && duel_t < 60) y += 2;
    if (lit && (lit & 2)) t = T_HURT, flip = 0;
    if (duel_state == DU_RAISE || duel_state == DU_SWING) oam = blade_draw(oam);
    c = flip ? 1 : 0;
    oam = put(oam, duel_x, y, (u8)(t + c), (u8)(PAL_RIVAL | flip));
    oam = put(oam, (u8)(duel_x + 8), y, (u8)(t + (c ^ 1)), (u8)(PAL_RIVAL | flip));
    oam = put(oam, duel_x, (u8)(y + 8), (u8)(t + 2 + c), (u8)(PAL_RIVAL | flip));
    oam = put(oam, (u8)(duel_x + 8), (u8)(y + 8), (u8)(t + 2 + (c ^ 1)), (u8)(PAL_RIVAL | flip));
    if (duel_state == DU_RAISE) oam = reach_draw(oam);
    return oam;
}

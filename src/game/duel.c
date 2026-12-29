#pragma bank 72   /* pinned: banks 1-63 are full (CLAUDE.md) */
// The Solmar duel (#1915). See duel.h.
#include <gb/gb.h>
#include <gb/cgb.h>

#include "audio/sfx.h"
#include "core/rng.h"
#include "core/types.h"
#include "content.h"
#include "game/boss_arena.h"
#include "game/bullet_kit.h"
#include "game/combat.h"
#include "game/boss_rush.h"
#include "game/duel.h"
#include "game/duel_art.h"
#include "game/enemy_ai.h"
#include "game/entity.h"
#include "game/fight_relief.h"
#include "game/finale_acts.h"
#include "game/hexa_boss.h"
#include "game/hexa_fall.h"
#include "game/player.h"
#include "game/procgen.h"
#include "game/puzzle.h"
#include "game/law_lock.h"
#include "game/dungeon_law.h"
#include "game/projectile.h"
#include "game/room.h"
#include "game/run_state.h"
#include "game/sram.h"
#include "game/status.h"
#include "game/unnamer_sky.h"
#include "render/class_palettes.h"
#include "render/hero_helper.h"
#include "render/hud.h"
#include "render/large_boss.h"
#include "render/palette.h"
#include "render/solmar_art.h"
#include "render/tiles.h"

#define EASY RUN_IS_EASY()

u8 duel_pending, duel_on;
u8 duel_rush;                         // a Boss Rush's eleventh fight: short acts
u16 duel_fell_at;                     // run_timer as he fell
u8 duel_state, duel_t, duel_face, duel_x, duel_y, duel_hits;
u8 duel_act, duel_kit;
static u8 next_kit, attacks;          // the swap under way; attacks since the last
static u8 backed;                     // he has tried to make room for a throw
u8 duel_fan;                          // the feathers' middle, set as the wings spread
static u8 star_x, star_y, star_t;     // where blades met
u8 duel_mp, duel_ward;
u8 duel_marks, duel_mark_x[3], duel_mark_y[3];
u8 duel_gap;
static u8 darts;                      // stings still to come
u8 duel_spells;                       // attacks since his last magic
u8 duel_warded;                       // this act's ward is spent
u16 duel_glow_cd;
// duel_bub_*: the boss overlay's DUEL guest (boss_overlay.h).
#define bub_dx duel_bub_dx
#define bub_dy duel_bub_dy
static u8 shown;                      // hits the row of hearts shows; 0xFF none
static u16 began;                     // run_state.run_timer at the end of the greeting
static u8 step_acc, dash_cd, taken;   // taken: hits since his last attack
static i8 dash_dx, dash_dy;
static u8 circle;                     // which way round the hero he walks
static u8 lit;                        // blink after a hit
// What he has seen of the hero (habits, below).
u8 duel_near, duel_far, duel_still;   // his leaking counts of three habits
u8 duel_sides, duel_answers;          // the last four ways out, a bit each; answers given
i8 duel_lead;                         // this attack is set for that side: -1, 0, 1
static u8 eye_x[DUEL_EYES], eye_y[DUEL_EYES], eye_at, eye_beat;
u8 duel_step;                          // of 32 a turn between two of his feathers
static u8 chain, keep;
static u8 own_max, own_hp;            // the hero's own hearts while they are lent out
static u8 still_x, still_y, from_x, from_y, ways, answered;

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
#define T_STAR   (T_BODY + 49)
#define T_RAY    (T_BODY + 50)
#define T_WING   (T_BODY + 51)
#define T_BIG    (T_BODY + 52)                       // 4: a quarter of the big star
#define T_BUBBLE (T_BODY + 56)                       // a quarter
#define T_MOTE   (T_BODY + 62)
#define T_GHOST  (T_BODY + 63)                       // 4: the next hero
#define T_ASCEND (T_BODY + 57)                       // 4: his Convergence form
#define T_SMALL  (T_BODY + 61)                       // a bubble on its way
#define DRIFTING(k) (duel_bub_t[k] >= DUEL_BUBBLE_LIFE - 48)
#define PAL_GHOST 5                                  // the borrowed hero's colours
#define PAL_RIVAL 7
#define PAL_BLADE 0
#define PAL_STAR  3                                  // no crawler here: white and gold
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
static const u16 star_pal[4] = {
    BGR555(0, 0, 0), BGR555(31, 31, 29), BGR555(20, 9, 3), BGR555(31, 25, 6)
};
// What he throws, by hero: a dark edge, the body, a light. Slot 5, once the
// swap's ghost is gone.
static const u16 kit_pal[5][4] = {
    { BGR555(0, 0, 0), BGR555(9, 4, 2), BGR555(29, 18, 6), BGR555(31, 28, 16) },
    { BGR555(0, 0, 0), BGR555(1, 7, 3), BGR555(5, 22, 8), BGR555(24, 30, 10) },
    { BGR555(0, 0, 0), BGR555(5, 1, 11), BGR555(12, 5, 22), BGR555(21, 10, 30) },
    { BGR555(0, 0, 0), BGR555(1, 5, 16), BGR555(8, 19, 31), BGR555(28, 31, 31) },
    { BGR555(0, 0, 0), BGR555(13, 3, 1), BGR555(30, 13, 2), BGR555(31, 27, 6) },
};
static const u16 rival_dawn[4] = SOLMAR_OBJ_PALETTE;
static const u16 rival_dusk[4] = {
    BGR555(0, 0, 0), BGR555(11, 6, 21), BGR555(3, 1, 8), BGR555(31, 22, 6)
};

// As the hero's own twin he begins with the attack that hero picked.
static u8 first_kit(void) {
    return PLAYER_IS_SOLMAR && player.class_id < 5 ? player.class_id : DK_SWORD;
}

static void eyes_open(void);

// A duel between equals: as he greets them the hero's hearts go, one by one,
// to DUEL_HEARTS. Gear buys none here.
static void hearts_even(void) {
    if (duel_t & 3) return;
    if (player.hp_max > DUEL_HEARTS * 2) player.hp_max -= 2;
    else if (player.hp_max < DUEL_HEARTS * 2) player.hp_max = DUEL_HEARTS * 2;
    else if (player.hp == player.hp_max) return;
    player.hp = player.hp_max;
    hud_redraw_hp();
    sfx_play(SFX_TICK);
}

// The duel is over, won or lost (room.c, once its death beat has run): the hero's
// own hearts again, then the title, or the rush's results.
screen_id_t duel_exit(void) BANKED {
    u8 won = duel_state == DU_FALL;
    duel_hearts_back();
    if (!duel_rush) return SCREEN_TITLE;
    duel_on = duel_rush = 0;
    return rush_after_solmar(won);
}

void duel_hearts_back(void) BANKED {
    if (!own_max) return;
    player.hp_max = own_max;
    player.hp = own_hp;
    own_max = 0;
    hud_redraw_hp();
}

// An act's hits: DUEL_HITS, or a Boss Rush's short acts; Easy halves either.
static u8 act_hits(void) {
    u8 n = duel_rush ? DUEL_RUSH_HITS : DUEL_HITS;
    return EASY ? (u8)(n >> 1) : n;
}

static void art_load(void) {
    solmar_rival_load(T_BODY);
    VBK_REG = 1;
    set_sprite_data(T_BLADE, 17, duel_blade_art);
    set_sprite_data(T_SMALL, 2, duel_blade_art + 17 * 16);      // and the mote
    VBK_REG = 0;
    palette_obj_load(PAL_STAR, duel_ward || duel_state == DU_WARD ? kit_pal[DK_BUBBLE] : star_pal);
    // His dusk twin when the hero is Solmar himself.
    palette_obj_load(PAL_RIVAL, PLAYER_IS_SOLMAR ? rival_dusk : rival_dawn);
    hero_helper_ghost(next_kit, T_GHOST);
    if (duel_state == DU_SWAP) class_palette_load_obj(PAL_GHOST, next_kit);
    else palette_obj_load(PAL_GHOST, kit_pal[duel_kit]);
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
    run_state.bosses_beaten = BOSSES_TO_WIN;      // see duel_stamp
    // Nothing of the last adventure's room is in this one.
    room_puzzle_kind = 0;
    law_switch_x = 0xFF;
    // Equal hearts, equal prices: no hero's own cut on a hit (Vespine paid half
    // for a feather). title.c takes it back.
    colossus_soak_carry = FIGHT_SOAK_OFF;
    law_lock_closed_dirs = 0;
    sky_room = SKY_OFF;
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
    duel_hits = act_hits();
    step_acc = dash_cd = taken = lit = star_t = 0;
    duel_act = attacks = backed = 0;
    eyes_open();
    chain = keep = 0;
    own_max = player.hp_max;
    own_hp = player.hp;
    duel_kit = next_kit = first_kit();
    shown = 0xFF;
    duel_ward = duel_marks = darts = duel_spells = duel_warded = 0;
    duel_mp = DUEL_MP;
    duel_glow_cd = 300;
    for (x = 0; x < DUEL_BUBBLES; ++x) duel_bub_t[x] = 0;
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

#define T_HEARTS 22                  // BG bank 1: face, empty, a sixth .. full
#define PAL_HEARTS 4                 // no cracked floor here
static const u16 heart_pal[2][4] = {
    { BGR555(3, 1, 7), BGR555(31, 23, 5), BGR555(11, 6, 15), BGR555(31, 30, 20) },
    { BGR555(3, 1, 7), BGR555(17, 9, 30), BGR555(11, 6, 15), BGR555(31, 24, 8) },
};

static void hearts_draw(void);

// The seal in the middle of the floor: half dawn, half dusk. Ink only: the
// tilemap below stays plain floor.
void duel_stamp(void) BANKED {
    u8 x, y, t, a;
    // The room was loaded with the last stage's walls (room_enter). From here on,
    // as in Hexa's sanctum, it is past the ninth boss: no stage's arena rules.
    run_state.bosses_beaten = BOSSES_TO_WIN;
    palette_bg_lock = 0;
    palette_bg_load(BGPAL_FLOOR, floor_pal);
    palette_bg_load(BGPAL_CRYSTAL, dawn_pal);
    palette_bg_load(BGPAL_DOOR, dusk_pal);
    VBK_REG = 1;
    set_bkg_data(T_SEAL, 64, duel_seal_art);
    set_bkg_data(T_HEARTS, 8, duel_heart_art);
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
    palette_bg_load(PAL_HEARTS, heart_pal[PLAYER_IS_SOLMAR ? 1 : 0]);
    shown = 0xFF;
    hearts_draw();
    art_load();                          // the Pack writes over OBJ tiles too
    // A MAX or a wash puts "the room's own" colours back: these are they. The
    // Pack and the title get the slots again in room_exit.
    palette_bg_lock = 0x1F;
}

// ------------------------------------------------------------ his hearts

// On the top wall, right-hand end: his face, then as many hearts as the hero
// has here. Each is six hits (Easy three).
static u8 heart_tile(u8 hits, u8 k) {
    u8 each = (u8)(act_hits() / DUEL_HEARTS), before = (u8)((k - 1) * each);
    u8 in = hits > before ? (u8)(hits - before) : 0;
    if (in > each) in = each;
    return (u8)(T_HEARTS + 1 + in * (u8)(6u / each));
}

static void hearts_draw(void) {
    u8 k, t, a = 0x08 | PAL_HEARTS;
    u8 x = ROOM_W - 2 - DUEL_HEARTS;
    if (shown == duel_hits) return;
    for (k = 0; k <= DUEL_HEARTS; ++k) {
        t = k ? heart_tile(duel_hits, k) : T_HEARTS;
        // After the first time only the cells that changed.
        if (shown != 0xFF && (!k || heart_tile(shown, k) == t)) continue;
        set_bkg_tiles((u8)(x + k), 0, 1, 1, &t);
        if (shown != 0xFF) continue;
        VBK_REG = 1;
        set_bkg_tiles((u8)(x + k), 0, 1, 1, &a);
        VBK_REG = 0;
    }
    shown = duel_hits;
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
    for (i = 0; i < DUEL_BUBBLES; ++i) duel_bub_t[i] = 0;
    duel_marks = 0;
}

// Act II: the sword and the feathers in turn. Act III: all five.
// His own sword, which throws feathers there, comes back between the others.
static const u8 round_iii[8] = {
    DK_CHARGE, DK_SWORD, DK_FAN, DK_SWORD, DK_BUBBLE, DK_SWORD, DK_STING, DK_SWORD
};
static u8 turn_iii;
static u8 second_kit(void) { return first_kit() == DK_FAN ? DK_SWORD : DK_FAN; }

static u8 after(u8 kit) {
    if (duel_act < DUEL_ACTS - 1) return kit == first_kit() ? second_kit() : first_kit();
    turn_iii = (u8)((turn_iii + 1) & 7);
    return round_iii[turn_iii];
}

// The next hero comes: shown over him for DUEL_SWAP_TICKS, all harmless.
static void swap_to(u8 kit) {
    next_kit = kit;
    attacks = backed = duel_ward = 0;
    go(DU_SWAP, DUEL_SWAP_TICKS);
    class_palette_load_obj(PAL_GHOST, kit);
    hero_helper_ghost(kit, T_GHOST);
    sfx_play(SFX_PORTAL);
}

// ------------------------------------------------------------ hits

// `n` clean hits at once. Past DUEL_HIT_CAP between two of his attacks they
// clink: no kit melts him.
static u8 lose(u8 n) {
    u8 room = (u8)(DUEL_HIT_CAP - taken);
    if (duel_state == DU_BOW || duel_state == DU_FALL || duel_state == DU_SWAP || !room) {
        sfx_play(SFX_TICK);
        return 0;
    }
    if (n > room) n = room;
    taken = (u8)(taken + n);
    duel_hits = duel_hits > n ? (u8)(duel_hits - n) : 0;
    lit = 12;
    sfx_play_boss_hit();
    if (!duel_hits && duel_act < DUEL_ACTS - 1) {
        // The act is won: a full row of hearts, and another hero's hand.
        ++duel_act;
        duel_hits = act_hits();
        taken = duel_warded = 0;
        duel_mp = DUEL_MP;
        quiet();
        turn_iii = duel_kit == DK_CHARGE ? 4 : 0;        // never the hand he has now
        swap_to(duel_act == DUEL_ACTS - 1 ? round_iii[turn_iii] : second_kit());
    } else if (!duel_hits) {
        go(DU_FALL, 180);
        sfx_play(SFX_CLEAR);
        // A rush's eleventh fight is its own record (boss_rush.c), not the duel's.
        if (!duel_rush) sram_meta_note_duel(EASY, (u16)(run_state.run_timer - began));
        duel_fell_at = run_state.run_timer;   // a rush's split stops at his fall, not its bow
        quiet();
    }
    return 1;
}

static void clash(void) {
    i8 dx = (u8)player.x > duel_x ? -1 : 1, k;
    // The star stands between them while the world holds its breath.
    star_x = (u8)(((u8)player.x + duel_x) >> 1);
    star_y = (u8)(((u8)player.y + duel_y) >> 1);
    star_t = DUEL_STAR_TICKS;
    duel_ward = 0;                       // it breaks his ward, too
    palette_obj_load(PAL_STAR, star_pal);
    g_hitstop = DUEL_FREEZE;
    sfx_play_clang();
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
    return duel_kit == DK_SWORD && (duel_state == DU_SWING
        || (duel_state == DU_RAISE && duel_t <= DUEL_CLASH_LATE));
}

u8 duel_shot(entity_t *shot, u8 i) BANKED {
    i16 sx = FIX8_TO_INT(shot->x), sy = FIX8_TO_INT(shot->y);
    u8 w = shot->hitbox >> 4, h = shot->hitbox & 15;
    if (sx + w <= (i16)duel_x + 2 || sx >= (i16)duel_x + 14
        || sy + h <= (i16)duel_y + 2 || sy >= (i16)duel_y + 15) return 0;
    if (lit) return 0;                   // one blade, one hit
    if (duel_ward && !PROJ_IS_WOLFKIN_BLADE(shot)) {
        sfx_play_armour();               // his ward turns shots, not blades
        entity_kill(i);
        return 2;
    }
    if (blade_is_out() && apart(duel_x, (u8)player.x) < DUEL_CLASH_NEAR
        && apart(duel_y, (u8)player.y) < DUEL_CLASH_NEAR) clash();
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

// ------------------------------------------------------------ his eyes

// He never reads a button. A ring holds where the hero stood and whether a shot
// or blade of theirs was out (bit 7 of eye_y), a place every three ticks; he
// looks at the oldest, 21 ticks ago.
static void eyes_open(void) {
    u8 k;
    for (k = 0; k < DUEL_EYES; ++k) { eye_x[k] = (u8)player.x; eye_y[k] = (u8)player.y; }
    duel_near = duel_far = duel_still = duel_sides = duel_answers = ways = answered = 0;
    duel_lead = 0;
}

static void eyes_tick(void) {
    u8 x, y, armed, i;
    const entity_t *o = entities;
    if (++eye_beat < 3) return;
    eye_beat = 0;
    x = eye_x[eye_at];
    y = eye_y[eye_at] & 0x7F;
    armed = eye_y[eye_at] & 0x80;
    eye_x[eye_at] = (u8)player.x;
    eye_y[eye_at] = (u8)player.y & 0x7F;
    for (i = 0; i < MAX_ENTITIES; ++i, ++o)
        if (o->type == ENT_PROJECTILE && (o->flags & EF_ACTIVE) && (o->flags & EF_PLAYER_PROJ)) {
            eye_y[eye_at] |= 0x80;
            break;
        }
    if (++eye_at == DUEL_EYES) eye_at = 0;
    i = apart(duel_x, x) > 52 || apart(duel_y, y) > 52;
    if (armed && !i) { if (duel_near < 60) duel_near += 2; } else if (duel_near) --duel_near;
    if (armed && i) { if (duel_far < 60) duel_far += 2; } else if (duel_far) --duel_far;
    if (apart(x, still_x) < 8 && apart(y, still_y) < 8) { if (duel_still < 60) ++duel_still; }
    else { still_x = x; still_y = y; duel_still = 0; }
}

// An attack is over: which way round him did the hero go from where it found them?
static void way_seen(void) {
    i8 dx = (i8)(((i16)from_x - duel_x) >> 1), dy = (i8)(((i16)from_y - duel_y) >> 1);
    i8 mx = (i8)(((i16)(u8)player.x - from_x) >> 1), my = (i8)(((i16)(u8)player.y - from_y) >> 1);
    i16 turn = (i16)dx * my - (i16)dy * mx;
    if (turn > -24 && turn < 24) return;        // to him or from him, or nowhere
    duel_sides = (u8)((duel_sides << 1 | (turn > 0 ? 1 : 0)) & 15);
    if (ways < 4) ++ways;
}

// The side three of the last four went: 1 clockwise, -1 not.
static i8 usual_way(void) {
    static const u8 ones[16] = { 0, 1, 1, 2, 1, 2, 2, 3, 1, 2, 2, 3, 2, 3, 3, 4 };
    u8 n = ones[duel_sides];
    return n > 2 ? 1 : (u8)(ways - n) > 2 ? -1 : 0;
}

// An answer goes on: that many more attacks before he rests, each with its
// whole warning, never two at once. In the last act every attack does.
static u8 follow_up(void) { return duel_act == DUEL_ACTS - 1 ? DUEL_FOLLOW_III : DUEL_FOLLOW_II; }

// Every second attack at most is an answer.
static void aim_by_habit(void) {
    duel_lead = 0;
    if (keep) { keep = 0; return; }
    if (!EASY && duel_act == DUEL_ACTS - 1) chain = DUEL_FOLLOW_III;
    if (answered) { answered = 0; return; }
    if (!duel_act || EASY) return;
    duel_lead = usual_way();
    if (duel_lead) { answered = 1; ++duel_answers; chain = follow_up(); }
}

// The hero's place, `px` on along the side he expects them to take.
static void led(u8 *x, u8 *y, u8 px) {
    i16 nx = *x, ny = *y;
    i8 d = duel_lead > 0 ? (i8)px : (i8)-(i8)px;
    if (!duel_lead) return;
    // Across the line from him to them, by its longer half.
    if (apart(duel_x, (u8)player.x) >= apart(duel_y, (u8)player.y)) ny += (u8)player.x > duel_x ? d : -d;
    else nx += (u8)player.y > duel_y ? -d : d;
    *x = nx < 18 ? 18 : nx > 142 ? 142 : (u8)nx;
    *y = ny < 20 ? 20 : ny > 118 ? 118 : (u8)ny;
}

static const u8 tells[5][2] = {          // Normal, Easy
    { DUEL_RAISE, DUEL_RAISE_EASY }, { DUEL_CHARGE, DUEL_CHARGE_EASY },
    { DUEL_FAN, DUEL_FAN_EASY }, { DUEL_BUBBLE, DUEL_BUBBLE_EASY },
    { DUEL_STING, DUEL_STING_EASY },
};

static u8 left_over(void) {
    u8 i;
    const entity_t *o = entities;
    // kit_live is only counted while bullets move: after quiet() it stayed at 5,
    // and he waited for them for good. So look at the air itself.
    for (i = 0; kit_live && i < MAX_ENTITIES; ++i, ++o)
        if (o->type == ENT_PROJECTILE && (o->flags & EF_ACTIVE) && o->ai_data[6] == KIT_MARKER) return 1;
    return duel_bub_t[0] || duel_bub_t[1] || duel_bub_t[2];
}

// The first spot is where the hero stands (a sting's a little to their usual
// side), the others are anywhere inside.
static void announce_marks(u8 n) {
    u8 k;
    for (k = 0; k < n; ++k) {
        u8 tries = 12;
        duel_mark_x[k] = (u8)((u8)player.x + 8);
        duel_mark_y[k] = (u8)((u8)player.y + 10);
        if (n == 1) led(&duel_mark_x[0], &duel_mark_y[0], DUEL_LEAD);
        // The usual way out of the first is marked, too: the other one is open.
        if (k == 1 && duel_lead) { led(&duel_mark_x[1], &duel_mark_y[1], 26); continue; }
        // The others anywhere inside, but never on the way out of the first.
        while (k && tries--) {
            duel_mark_x[k] = (u8)(20 + (rng_next_u8() & 127) - (rng_next_u8() & 7));
            duel_mark_y[k] = (u8)(24 + (rng_next_u8() & 63) + (rng_next_u8() & 31));
            if (duel_mark_x[k] > 144 || duel_mark_x[k] < 16) continue;
            if (apart(duel_mark_x[k], duel_mark_x[0]) > DUEL_MARK_AWAY
                || apart(duel_mark_y[k], duel_mark_y[0]) > DUEL_MARK_AWAY) break;
        }
        if (k && tries == 0xFF) { duel_marks = k; return; }
    }
    duel_marks = n;
}

static u8 hero_within(u8 x, u8 y, u8 r) {
    return apart((u8)((u8)player.x + 8), x) < r && apart((u8)((u8)player.y + 12), y) < r;
}

#define MID_X 72
#define MID_Y 60
// His Convergence starts from the middle of the seal.
static void to_middle(void) {
    if (apart(duel_x, MID_X) < 3 && apart(duel_y, MID_Y) < 3) {
        duel_x = MID_X;
        duel_y = MID_Y;
        duel_face = 2;
        taken = 0;
        duel_glow_cd = DUEL_GLOW_EVERY;
        duel_gap = rng_next_u8() & 7;
        go(DU_GLOW, EASY ? DUEL_GLOW_EASY : DUEL_GLOW);
        sfx_play(SFX_ROAR);
        return;
    }
    step(duel_x < MID_X ? 1 : duel_x > MID_X ? -1 : 0, duel_y < MID_Y ? 1 : duel_y > MID_Y ? -1 : 0);
}

// Where the bubbles will hang: on the hero, and one to each side. Marked from
// the moment he fills his cheeks until they are there.
static void announce_bubbles(void) {
    static const i8 to_x[3] = { 0, -44, 44 }, to_y[3] = { 0, 26, -26 };
    u8 k;
    for (k = 0; k < DUEL_BUBBLES; ++k) {
        i16 x = (i16)(u8)player.x + 8 + to_x[k], y = (i16)(u8)player.y + 10 + to_y[k];
        duel_mark_x[k] = x < 20 ? 20 : x > 140 ? 140 : (u8)x;
        duel_mark_y[k] = y < 22 ? 22 : y > 116 ? 116 : (u8)y;
    }
    duel_marks = DUEL_BUBBLES;
}

static void bubbles_blow(void) {
    u8 k;
    for (k = 0; k < DUEL_BUBBLES; ++k) {
        duel_bub_x[k] = (u8)(duel_x + 8);
        duel_bub_y[k] = (u8)(duel_y + 8);
        duel_bub_t[k] = DUEL_BUBBLE_LIFE;
        // To its mark in 48 ticks, by eighths of a pixel.
        bub_dx[k] = (i8)(((i16)duel_mark_x[k] - (duel_x + 8)) / 6);
        bub_dy[k] = (i8)(((i16)duel_mark_y[k] - (duel_y + 8)) / 6);
    }
}

static i8 eighths(i8 v, u8 t) {          // v / 8 a tick, spread over eight ticks
    i8 w = v >> 3;
    return (i8)(w + ((u8)(v & 7) > (u8)(t & 7) ? 1 : 0));
}

static void bubbles_tick(void) {
    u8 k, i;
    entity_t *o;
    // They arrive together, now: before one can burst and take the moment with it.
    if (duel_bub_t[0] == DUEL_BUBBLE_LIFE - 48) duel_marks = 0;
    for (k = 0; k < DUEL_BUBBLES; ++k) {
        if (!duel_bub_t[k]) continue;
        --duel_bub_t[k];
        // On its way it is small and touches nobody: the marks are the truth.
        if (DRIFTING(k)) {
            u8 x = (u8)(duel_bub_x[k] + eighths(bub_dx[k], duel_bub_t[k])), y = (u8)(duel_bub_y[k] + eighths(bub_dy[k], duel_bub_t[k]));
            if (x >= 16 && x <= 144) duel_bub_x[k] = x;
            if (y >= 16 && y <= 120) duel_bub_y[k] = y;
            continue;
        }
        if (hero_within(duel_bub_x[k], duel_bub_y[k], 10)) { hurt(DUEL_HURT); duel_bub_t[k] = 0; }
        // The hero's shots and blades pop them.
        for (i = 0, o = entities; duel_bub_t[k] && i < MAX_ENTITIES; ++i, ++o)
            if (o->type == ENT_PROJECTILE && (o->flags & EF_ACTIVE) && (o->flags & EF_PLAYER_PROJ)
                && apart((u8)(o->x + 4), duel_bub_x[k]) < 11 && apart((u8)(o->y + 4), duel_bub_y[k]) < 11) {
                duel_bub_t[k] = 0;
                sfx_play(SFX_HIT);
            }
        if (!duel_bub_t[k]) fx_spawn(SPR_FX_IMPACT, 6, (i16)duel_bub_x[k] - 4, (i16)duel_bub_y[k] - 4, 6);
    }
}

// Along his row or column to the wall; 1 when he is there.
static u8 charge_on(void) {
    u8 k, x = duel_x, y = duel_y;
    for (k = 0; k < DUEL_CHARGE_PX; ++k)
        step(duel_face == 1 ? 1 : duel_face == 3 ? -1 : 0, duel_face == 2 ? 1 : duel_face == 0 ? -1 : 0);
    if (apart(duel_x, (u8)player.x) < 12 && apart(duel_y, (u8)player.y) < 12) hurt(DUEL_HURT);
    return x == duel_x && y == duel_y;
}

// One dart: 8 px a tick to the mark; 1 when he is there.
static u8 dart_on(void) {
    u8 k, tx = (u8)(duel_mark_x[0] - 8), ty = (u8)(duel_mark_y[0] - 10), x = duel_x, y = duel_y;
    for (k = 0; k < 8; ++k)
        step(duel_x < tx ? 1 : duel_x > tx ? -1 : 0, duel_y < ty ? 1 : duel_y > ty ? -1 : 0);
    if (x != duel_x || y != duel_y) return 0;
    if (hero_within(duel_mark_x[0], (u8)(duel_mark_y[0] + 2), 12)) hurt(DUEL_HURT);
    return 1;
}

static void burn_lanes(void) {
    u8 k;
    if (!kit_ready()) return;
    // Its price whatever the armour, as his sword's.
    kit_damage = (u8)(DUEL_HURT + status_player_effective_stat(QSTATUS_STAT_DEF));
    for (k = 0; k < 8; ++k)
        if (k != duel_gap) kit_shot((u8)(duel_x + 8), (u8)(duel_y + 8), (u8)(k << 2), KIT_BOLT);
}

// His magic, three marks.
static void cast_it(void) {
    duel_spells = 0;
    --duel_mp;
    announce_marks(3);
    if (!keep) taken = 0;
    from_x = (u8)player.x;
    from_y = (u8)player.y;
    go(DU_CAST, EASY ? DUEL_CAST_EASY : DUEL_CAST);
    sfx_play(SFX_TICK);
}

// The three habits answered by a move instead of an aim; from Act II, not on Easy.
static u8 habit_answered(i8 tx, i8 ty, u8 near) {
    if (!duel_act || EASY || answered) return 0;
    duel_lead = 0;
    if (duel_still > DUEL_STILL && duel_mp) cast_it();             // move!
    else if (near && duel_near > DUEL_RUSHED && !dash_cd) start_dash(-tx, -ty);
    else if (!near && duel_far > DUEL_SHY && !dash_cd) start_dash(tx, ty);
    else return 0;
    answered = 1;
    chain = follow_up();
    duel_near = duel_far = duel_still = 0;
    ++duel_answers;
    return 1;
}

// The last act's sword throws them, too.
static u8 sword_throws(void) {
    return duel_kit == DK_SWORD && !EASY && duel_act == DUEL_ACTS - 1;
}

// Five feathers, `duel_fan` the middle one's way, in Corvin's violet.
static void throw_fan(void) {
    u8 k;
    entity_t *o = entities;
    if (!kit_ready()) return;
    // Its price whatever the armour, as his sword's.
    // Corvin knows these feathers: in Act II, which is made of them, they cost
    // Corvin half. (1 win in 13 at the average, before.)
    k = !PLAYER_IS_SOLMAR && player.class_id == DK_FAN && duel_act < DUEL_ACTS - 1 ? DUEL_HURT / 2 : DUEL_HURT;
    kit_damage = EASY ? 1 : (u8)(k + status_player_effective_stat(QSTATUS_STAT_DEF));
    kit_ring((u8)(duel_x + 8), (u8)(duel_y + 8), duel_fan, duel_step, sword_throws() ? DUEL_FEATHERS_III : DUEL_FEATHERS, KIT_BLADE);
    for (k = 0; k < MAX_ENTITIES; ++k, ++o)
        if (o->type == ENT_PROJECTILE && o->ai_data[6] == KIT_MARKER)
            o->palette = (u8)((o->palette & 0xF8) | PAL_GHOST);
}

static void walk(void) {
    u8 hx = (u8)player.x, hy = (u8)player.y;
    u8 ax = apart(duel_x, hx), ay = apart(duel_y, hy);
    i8 tx = hx > duel_x ? 1 : hx < duel_x ? -1 : 0;
    i8 ty = hy > duel_y ? 1 : hy < duel_y ? -1 : 0;
    face_hero();
    if (dash_cd) --dash_cd;
    if (duel_t) --duel_t;
    // Rested, and nothing of the last attack left, hanging bubbles included:
    // never two warnings at once.
    if (!duel_t && !left_over()) {
        u8 near = duel_kit == DK_SWORD ? ax < 24 && ay < 24 : ax < 36 && ay < 36;
        // Only now: a swap under hanging bubbles gave them the next hero's colours.
        if (duel_act && attacks >= (duel_act == 1 ? DUEL_SWAP_II : DUEL_SWAP_III)) {
            swap_to(after(duel_kit));
            return;
        }
        if (duel_act == DUEL_ACTS - 1 && !duel_glow_cd) { to_middle(); return; }
        // Half an act down he wards himself, once.
        if (!duel_warded && duel_mp > 1 && duel_hits <= (u8)(act_hits() >> 1)) {
            duel_warded = 1;
            duel_mp -= 2;
            palette_obj_load(PAL_STAR, kit_pal[DK_BUBBLE]);    // blue: never a mark's yellow
            go(DU_WARD, DUEL_WARD_RAISE);
            sfx_play_cue(SFX_CUE_CONFIRM);
            return;
        }
        if (duel_spells >= DUEL_CAST_EVERY - 1 && duel_mp) {
            aim_by_habit();
            cast_it();
            return;
        }
        if (habit_answered(tx, ty, near)) return;
        if (duel_kit != DK_SWORD && near && !backed && !dash_cd) {
            backed = 1;                  // room for a throw, if there is any
            start_dash(-tx, -ty);
            return;
        }
        if (duel_kit == DK_SWORD ? near || sword_throws()
            : duel_kit == DK_CHARGE ? (ax < 5 || ay < 5) && (!near || backed)
            : (!near || backed)) {
            if (!keep) taken = 0;
            backed = 0;
            ++duel_spells;
            aim_by_habit();
            from_x = (u8)player.x;
            from_y = (u8)player.y;
            // The gaps stay about as wide from near and from afar.
            duel_step = DUEL_FAN_STEP;
            if (!EASY && (ax < DUEL_FAN_CLOSE && ay < DUEL_FAN_CLOSE)) ++duel_step;
            else if (duel_act && !EASY && (ax > DUEL_FAN_NEAR || ay > DUEL_FAN_NEAR)) --duel_step;
            if (sword_throws()) palette_obj_load(PAL_GHOST, kit_pal[DK_FAN]);
            if (duel_kit == DK_FAN || sword_throws())
                // One of 32 ways: kit_aim's 16 missed the hero by up to 10 px.
                duel_fan = (u8)((aim32((i16)(u8)player.x - duel_x, (i16)(u8)player.y + 4 - duel_y) + duel_lead) & 31);
            if (duel_kit == DK_STING) { darts = DUEL_STINGS; announce_marks(1); }
            if (duel_kit == DK_BUBBLE) announce_bubbles();
            go(DU_RAISE, tells[duel_kit][EASY ? 1 : 0]);
            sfx_play(SFX_TICK);
            return;
        }
    }
    // Far off he dashes in, as a hero would.
    if (!duel_t && duel_kit == DK_SWORD && !dash_cd && (ax > 48 || ay > 48)) {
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
    // Sauran's charge wants the hero's row or column: the nearer one.
    if (duel_kit == DK_CHARGE) {
        if (ax < 5 || ay < 5) step(ax < 5 ? 0 : -tx, ay < 5 ? 0 : -ty);
        else if (ax >= ay) step(0, ty);
        else step(tx, 0);
        return;
    }
    step(ax > 4 ? tx : 0, ay > 4 ? ty : 0);
}

static u8 rest_ticks(void) {
    if (chain) { --chain; keep = 1; return 6; }
    if (EASY) return DUEL_REST;
    return duel_act == DUEL_ACTS - 1 ? DUEL_REST_LAST : DUEL_REST_HARD;
}

void duel_tick(entity_t *core) BANKED {
    u8 k, n;
    // A blast or a status took health past duel_shot: whole hits of it.
    n = (u8)(duel_hits * DUEL_HP_UNIT);
    if (core->hp < n && duel_hits && !lit) lose((u8)(n - core->hp) > 16u ? 2 : 1);
    eyes_tick();
    if (lit) --lit;
    if (star_t) --star_t;
    if (duel_ward) --duel_ward;
    if (duel_glow_cd && duel_act == DUEL_ACTS - 1) --duel_glow_cd;
    if (left_over()) bubbles_tick();
    switch (duel_state) {
    case DU_BOW:
        player.iframes = 2;
        face_hero();
        hearts_even();
        if (!--duel_t) { began = run_state.run_timer; go(DU_WALK, 40); }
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
        switch (duel_kit) {
        case DK_FAN:
            // One feather where the hero stood, two either side: a step from
            // there is a gap. Aimed as the wings spread, or nobody could tell.
            throw_fan();
            go(DU_REST, rest_ticks());
            sfx_play(SFX_DASH);
            break;
        case DK_BUBBLE:
            bubbles_blow();
            go(DU_REST, rest_ticks());
            sfx_play(SFX_HEART);
            break;
        default:
            if (sword_throws()) throw_fan();
            go(DU_SWING, DUEL_SWING_TICKS);
            sfx_play(duel_kit == DK_SWORD ? SFX_HIT : SFX_DASH);
        }
        break;
    case DU_SWING:
        if (duel_kit == DK_CHARGE) {
            if (!charge_on()) break;
            room_shake(1, 8);
            sfx_play(SFX_HIT);
            go(DU_REST, rest_ticks());
            break;
        }
        if (duel_kit == DK_STING) {
            if (!dart_on()) break;
            duel_marks = 0;
            if (--darts) {
                announce_marks(1);
                go(DU_RAISE, tells[DK_STING][EASY ? 1 : 0]);
                sfx_play(SFX_TICK);
            } else go(DU_REST, rest_ticks());
            break;
        }
        if (sword_reaches()) hurt(DUEL_HURT);
        if (!--duel_t) go(DU_REST, rest_ticks());
        break;
    case DU_CAST:
        face_hero();
        if (--duel_t) break;
        for (k = 0; k < duel_marks; ++k) {
            fx_spawn(SPR_FX_IMPACT, 5, (i16)duel_mark_x[k] - 4, (i16)duel_mark_y[k] - 4, 14);
            if (hero_within(duel_mark_x[k], (u8)(duel_mark_y[k] + 2), 13)) hurt(DUEL_HURT);
        }
        duel_marks = 0;
        room_shake(1, 8);
        sfx_play(SFX_DEATH);
        go(DU_REST, rest_ticks());
        break;
    case DU_WARD:
        if (--duel_t) break;
        duel_ward = DUEL_WARD_TICKS;
        go(DU_WALK, 30);
        break;
    case DU_GLOW:
        if (--duel_t) break;
        go(DU_BURN, 36);
        sfx_play(SFX_DEATH);
        room_shake(1, 16);
        break;
    case DU_BURN:                        // two bolts down each lane
        if (duel_t == 36 || duel_t == 18) burn_lanes();
        if (!--duel_t) go(DU_REST, DUEL_REST);
        break;
    case DU_SWAP:
        player.iframes = player.iframes < 2 ? 2 : player.iframes;
        face_hero();
        if (--duel_t) break;
        duel_kit = next_kit;
        palette_obj_load(PAL_GHOST, kit_pal[duel_kit]);
        go(DU_WALK, 24);
        break;
    case DU_REST:
    case DU_CLASH:
        if (--duel_t) break;
        circle ^= 1;
        ++attacks;
        way_seen();
        // Then round the hero for a while, less with every act.
        n = rng_next_u8();
        go(DU_WALK, EASY || !duel_act ? (u8)(40 + (n & 31))
            : duel_act == 1 ? (u8)(4 + (n & 31)) : (u8)(2 + (n & 15)));
        break;
    default:                             // beaten: he bows, then the title
        player.iframes = 2;
        if (duel_t == 170) {             // the seal is one whole sun
            palette_bg_lock = 0;
            palette_bg_load(BGPAL_DOOR, dawn_pal);
            palette_bg_lock = 0x1F;
        }
        if (duel_t == 150) { duel_hearts_back(); sfx_play(SFX_HEART); }
        if (duel_t && !--duel_t) death_timer = 2;    // room.c: off to the title
        break;
    }
    hearts_draw();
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

static u8 dot(u8 oam, u8 x, u8 y) { return put(oam, (u8)(x - 4), (u8)(y - 4), T_DOT, 4); }

// Each marked spot: the corners of what it strikes.
static u8 marks_draw(u8 oam) {
    u8 k, c;
    for (k = 0; k < duel_marks; ++k)
        for (c = 0; c < 4; ++c)
            oam = dot(oam, (u8)(duel_mark_x[k] + ((c & 1) ? 10 : -10)), (u8)(duel_mark_y[k] + ((c & 2) ? 10 : -10)));
    return oam;
}

// Sauran's lane: a dot every 20 px to the wall.
static u8 lane_draw(u8 oam) {
    u8 x = (u8)(duel_x + 8), y = (u8)(duel_y + 8), k;
    for (k = 0; k < 6; ++k) {
        if (duel_face == 1) x += 20; else if (duel_face == 3) x -= 20;
        else if (duel_face == 2) y += 20; else y -= 20;
        if (x < 12 || x > 148 || y < 12 || y > 124) break;
        oam = dot(oam, x, y);
    }
    return oam;
}

static u8 bubbles_draw(u8 oam) {
    u8 k, c;
    for (k = 0; k < DUEL_BUBBLES; ++k) {
        if (!duel_bub_t[k] || (duel_bub_t[k] < 30 && (duel_bub_t[k] & 2))) continue;
        if (DRIFTING(k)) {
            oam = put(oam, (u8)(duel_bub_x[k] - 4), (u8)(duel_bub_y[k] - 4), T_SMALL, PAL_GHOST);
            continue;
        }
        for (c = 0; c < 4; ++c)
            oam = put(oam, (u8)(duel_bub_x[k] - 8 + ((c & 1) << 3)), (u8)(duel_bub_y[k] - 8 + ((c & 2) << 2)), T_BUBBLE,
                      (u8)(PAL_GHOST | ((c & 1) ? S_FLIPX : 0) | ((c & 2) ? S_FLIPY : 0)));
    }
    return oam;
}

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

// 32x32 through the freeze and a little longer, then a small one whose two rays
// fly apart. Never the whole screen.
static u8 star_draw(u8 oam) {
    u8 k, far = (u8)(6 + ((DUEL_STAR_TICKS - star_t) >> 1));
    if (star_t > DUEL_STAR_TICKS - DUEL_STAR_BIG) {
        for (k = 0; k < 16; ++k) {
            u8 c = k & 3, w = k >> 2, fx = c > 1, fy = w > 1;
            oam = put(oam, (u8)(star_x - 8 + (c << 3)), (u8)(star_y - 8 + (w << 3)),
                      (u8)(T_BIG + (fx ? 3 - c : c) + ((fy ? 3 - w : w) << 1)),
                      (u8)(PAL_STAR | (fx ? S_FLIPX : 0) | (fy ? S_FLIPY : 0)));
        }
        return oam;
    }
    for (k = 0; k < 4; ++k)
        oam = put(oam, (u8)(star_x + ((k & 1) << 3)), (u8)(star_y + ((k & 2) << 2)), T_STAR,
                  (u8)(PAL_STAR | ((k & 1) ? S_FLIPX : 0) | ((k & 2) ? S_FLIPY : 0)));
    oam = put(oam, (u8)(star_x + 4 - 8 - far), (u8)(star_y + 4), T_RAY, PAL_STAR);
    return put(oam, (u8)(star_x + 4 + 8 + far), (u8)(star_y + 4), T_RAY, PAL_STAR | S_FLIPX);
}

// 18 px round him, by the kit's angles (0 north, clockwise, 32 a turn).
static const i8 ring_x[32] = {
    0, 4, 7, 10, 13, 15, 17, 18, 18, 18, 17, 15, 13, 10, 7, 4, 0, -4, -7, -10, -13, -15, -17, -18, -18, -18, -17, -15, -13, -10, -7, -4
};

// The Convergence's lanes, three dots each; the missing one has none.
static u8 lanes_draw(u8 oam) {
    u8 k, d, a;
    for (d = 0; d < 8; ++d) {
        if (d == duel_gap) continue;
        a = (u8)(d << 2);
        for (k = 1; k < 4; ++k)
            oam = dot(oam, (u8)(duel_x + 8 + ring_x[a] * (i8)k), (u8)(duel_y + 8 + ring_x[(a + 24) & 31] * (i8)k));
    }
    return oam;
}

// Six blue motes circling him: his ward goes up, one by one as the hero's held B
// shows them, or stands.
static u8 motes_draw(u8 oam) {
    u8 k, a = (u8)(entity_anim_counter & 31);
    u8 n = duel_state == DU_WARD ? (u8)(1 + ((DUEL_WARD_RAISE - duel_t) >> 2)) : 6;
    if (n > 6) n = 6;
    for (k = 0; k < n; ++k, a += (k & 1) ? 5 : 6)
        oam = put(oam, (u8)(duel_x + 4 + ring_x[a & 31]), (u8)(duel_y + 4 + ring_x[(a + 24) & 31]), T_MOTE, PAL_STAR);
    return oam;
}

// Corvin's wings on him, beating faster as the feathers come, and a dot in
// each feather's way.
// Each feather's way: a dot by his wings, or outside the sword's reach.
static u8 fan_dots(u8 oam) {
    u8 n = duel_kit == DK_SWORD ? DUEL_FEATHERS_III : DUEL_FEATHERS;
    u8 k, a = (u8)(duel_fan - duel_step * (n >> 1));
    u8 far = duel_kit == DK_SWORD ? 5 : 2;
    for (k = 0; k < n; ++k, a += duel_step) {
        i16 x = (i16)duel_x + 4 + ((i16)ring_x[a & 31] * far >> 1);
        i16 y = (i16)duel_y + 4 + ((i16)ring_x[(a + 24) & 31] * far >> 1);
        if (x > 0 && x < 152 && y > 0 && y < 128) oam = put(oam, (u8)x, (u8)y, T_DOT, 4);
    }
    return oam;
}

static u8 wings_draw(u8 oam) {
    u8 y = (u8)(duel_y + ((duel_t & (duel_t < 14 ? 2 : 4)) ? 1 : 5));
    oam = put(oam, (u8)(duel_x - 7), y, T_WING, PAL_GHOST);
    oam = put(oam, (u8)(duel_x + 15), y, T_WING, PAL_GHOST | S_FLIPX);
    return fan_dots(oam);
}

// The next hero over him, a ghost: every other pair of frames.
static u8 ghost_draw(u8 oam) {
    u8 k;
    u8 y = (u8)(duel_y > 28 ? duel_y - 20 : duel_y + 18);
    if (duel_t & 2) return oam;
    for (k = 0; k < 4; ++k)
        oam = put(oam, (u8)(duel_x + ((k & 1) << 3)), (u8)(y + ((k & 2) << 2)), (u8)(T_GHOST + k), PAL_GHOST);
    return oam;
}

u8 duel_draw(u8 oam) BANKED {
    u8 view = duel_face == 0 ? 2 : duel_face == 2 ? 0 : 1;
    // The art's side view faces right.
    u8 flip = duel_face == 3 ? S_FLIPX : 0;
    u8 t = T_IDLE(view), y = duel_y, c;
    if (duel_state == DU_WALK) t += (entity_anim_counter & 8) ? 4 : 8;
    else if (duel_state == DU_DASH) t += 4;
    else if (duel_state == DU_FALL) { t = T_HURT; flip = 0; }
    else if (duel_state == DU_GLOW || duel_state == DU_BURN) { t = T_ASCEND; flip = 0; y -= (duel_t >> 2) & 1; }
    else if (duel_state == DU_RAISE && duel_kit == DK_CHARGE) y += 2;      // he crouches
    else if (duel_state == DU_RAISE && duel_kit == DK_STING) y -= (duel_t >> 1) & 1;
    else if (duel_state == DU_REST || duel_state == DU_CLASH) y += (duel_t >> 3) & 1;   // he pants
    else if (duel_state == DU_BOW && duel_t > 30 && duel_t < 60) y += 2;
    if (lit && (lit & 2)) t = T_HURT, flip = 0;
    if (star_t) oam = star_draw(oam);
    if (duel_state == DU_SWAP) oam = ghost_draw(oam);
    if (duel_state == DU_RAISE && duel_kit == DK_FAN) oam = wings_draw(oam);
    else if (duel_kit == DK_SWORD && (duel_state == DU_RAISE || duel_state == DU_SWING)) oam = blade_draw(oam);
    if (duel_state == DU_WARD || duel_ward) oam = motes_draw(oam);
    c = flip ? 1 : 0;
    oam = put(oam, duel_x, y, (u8)(t + c), (u8)(PAL_RIVAL | flip));
    oam = put(oam, (u8)(duel_x + 8), y, (u8)(t + (c ^ 1)), (u8)(PAL_RIVAL | flip));
    oam = put(oam, duel_x, (u8)(y + 8), (u8)(t + 2 + c), (u8)(PAL_RIVAL | flip));
    oam = put(oam, (u8)(duel_x + 8), (u8)(y + 8), (u8)(t + 2 + (c ^ 1)), (u8)(PAL_RIVAL | flip));
    if (duel_state == DU_RAISE && duel_kit == DK_SWORD) {
        oam = reach_draw(oam);
        if (sword_throws()) oam = fan_dots(oam);
    }
    if (duel_state == DU_RAISE && duel_kit == DK_CHARGE) oam = lane_draw(oam);
    if (duel_marks) oam = marks_draw(oam);
    // Picsean's cheeks: a bubble at his mouth, trembling as it fills.
    if (duel_state == DU_RAISE && duel_kit == DK_BUBBLE)
        oam = put(oam, (u8)(duel_face == 3 ? duel_x - 7 : duel_face == 1 ? duel_x + 15 : duel_x + 4),
                  (u8)(duel_y + 3 + (duel_t < 14 ? (duel_t & 1) : 0)), T_BUBBLE, PAL_GHOST);
    if (duel_state == DU_GLOW) oam = lanes_draw(oam);
    oam = bubbles_draw(oam);
    return oam;
}

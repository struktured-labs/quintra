#pragma bank 32
// Late-game mini-boss framework.
//
// Stages 6-9 used to reuse the 16x16 Stone Sentinel (6) or a stage-tinted
// Dread Bell, the Bellwarden (7-9). This file adds a table
// of larger (32x32) mini-boss types whose attacks are rows of data: each row
// names a pattern executor and its wind-up, active and cooldown frames, shot
// count and speed. One shared state machine runs every row; adding a boss or
// retuning one means editing the tables below and nothing else.
//
// Lives in bank 32 on purpose: banks 1-31 are full. See the PR notes on the
// 1 MB ROM.

#include <gb/gb.h>

#include "audio/sfx.h"
#include "core/rng.h"
#include "core/types.h"
#include "game/enemy_ai.h"
#include "game/enemy_new_draw.h"
#include "game/entity.h"
#include "game/late_miniboss.h"
#include "game/player.h"
#include "game/projectile.h"
#include "game/rare_enemy.h"
#include "game/room.h"
#include "game/run_state.h"
#include "render/large_boss.h"
#include "render/late_miniboss_art.h"
#include "render/tiles.h"
#include "content.h"

BANKREF(late_miniboss_convert)

typedef struct {
    u8 kind;      // LATE_MB_PAT_*
    u8 windup;    // telegraph frames before anything moves or fires
    u8 active;    // dash: travel frames; ring/fan: strike-pose hold
    u8 cooldown;  // pursuit frames before the next wind-up
    u8 shots;     // projectiles (ring, fan); 0 for a dash
    u8 speed;     // px/frame: shot speed, or dash speed
    u8 tell_pal;  // OBJ palette the body strobes during the wind-up
} late_mb_pattern_t;

#define LATE_MB_MAX_PATTERNS 6
// Frames of plain pursuit between the enrage roar and the first enraged
// wind-up: the hero sees the new colour before anything new is thrown.
#define LATE_MB_ENRAGE_PAUSE 30

typedef struct {
    u8 hp;            // Normal; Easy halves it, as the Sentinel does
    u8 contact_dmg;   // touching the body, including a dash
    u8 shot_dmg;      // each projectile
    u8 palette;       // resting OBJ palette
    u8 art;           // late_miniboss_art_load() id
    u8 tile_idle, tile_tell, tile_strike;   // bank-1 OBJ pose bases
    u8 tile_flap;     // 8 outer ring tiles of a 2nd idle frame; 0 = none
    u8 first_delay;   // frames of pursuit before the first wind-up
    u8 n_patterns;
    // At half HP or less the body roars once and from then on loops
    // pattern[n_patterns .. n_patterns + n_enrage - 1] instead, resting in
    // enrage_pal. 0 = no second phase.
    u8 n_enrage;
    u8 enrage_pal;
    late_mb_pattern_t pattern[LATE_MB_MAX_PATTERNS];   // run in order, looping
} late_mb_type_t;

// ======================= BALANCE TABLE (PROPOSED) =======================
// None of these numbers is approved by the owner. Change them here.
//
// Gloam Reaver, stage 6 (Shadow Keep). For scale: the Sentinel it replaces
// has 145 HP there on Normal and deals 3; the stage 7 Bellwarden has 39.
static const late_mb_type_t late_mb_types[] = {
    {
        190,                    // HP (Normal). Easy: 95
        3,                      // contact damage
        3,                      // shot damage
        6,                      // palette: stage tint
        0,                      // art id
        GLOAM_TILE_IDLE, GLOAM_TILE_TELL, GLOAM_TILE_STRIKE,
        GLOAM_TILE_FLAP,        // wingbeat while resting
        50,                     // first wind-up starts 50 frames after spawn
        // #2100: a second phase like the later Reavers': from half HP the
        // same three, quicker and a shot wider, resting in red.
        3, 3, 4,
        {
            //  kind             windup active cooldown shots speed tell_pal
            { LATE_MB_PAT_DASH,   36,    28,    70,      0,    3,    4 },  // red
            { LATE_MB_PAT_RING,   40,    14,    80,      8,    2,    5 },  // gold
            { LATE_MB_PAT_FAN,    32,    14,    60,      3,    2,    3 },  // ice
            // enraged
            { LATE_MB_PAT_DASH,   32,    28,    52,      0,    3,    4 },
            { LATE_MB_PAT_RING,   36,    14,    60,     10,    2,    5 },
            { LATE_MB_PAT_FAN,    30,    14,    46,      5,    2,    3 },
        },
    },
    // Stages 7-9 (#1282): the Bellwarden, a 39-47 HP Dread Bell, was a
    // step down from the Reaver. Each now gets the Reaver's 32x32 body in
    // its own stage tint (palette 6) and a pattern loop a step past the
    // last, then a faster enraged loop from half HP, resting in red.
    // Every wind-up stays at 30 frames or more.
    {
        200, 3, 3, 6, 0,        // Gilded Reaver, Golden Temple. Easy: 100
        GLOAM_TILE_IDLE, GLOAM_TILE_TELL, GLOAM_TILE_STRIKE,
        GLOAM_TILE_FLAP,
        50,
        3, 3, 4,
        {
            { LATE_MB_PAT_FAN,    32,    14,    60,      5,    2,    3 },
            { LATE_MB_PAT_DASH,   36,    28,    64,      0,    3,    4 },
            { LATE_MB_PAT_RING,   40,    14,    72,     10,    2,    5 },
            // enraged
            { LATE_MB_PAT_DASH,   30,    30,    44,      0,    4,    4 },
            { LATE_MB_PAT_RING,   34,    14,    52,     12,    2,    5 },
            { LATE_MB_PAT_FAN,    30,    14,    44,      5,    3,    3 },
        },
    },
    {
        210, 4, 3, 6, 0,        // Blood Reaver, Bloodmoon. Easy: 105
        GLOAM_TILE_IDLE, GLOAM_TILE_TELL, GLOAM_TILE_STRIKE,
        GLOAM_TILE_FLAP,
        46,
        3, 3, 4,
        {
            { LATE_MB_PAT_DASH,   34,    28,    56,      0,    3,    4 },
            { LATE_MB_PAT_FAN,    30,    14,    56,      5,    3,    3 },
            { LATE_MB_PAT_RING,   38,    14,    64,     10,    2,    5 },
            // enraged
            { LATE_MB_PAT_FAN,    30,    14,    40,      7,    3,    3 },
            { LATE_MB_PAT_DASH,   30,    30,    40,      0,    4,    4 },
            { LATE_MB_PAT_RING,   34,    14,    48,     12,    3,    5 },
        },
    },
    {
        220, 4, 4, 6, 0,        // Void Reaver, Void Sanctum. Easy: 110
        GLOAM_TILE_IDLE, GLOAM_TILE_TELL, GLOAM_TILE_STRIKE,
        GLOAM_TILE_FLAP,
        44,
        3, 3, 4,
        {
            { LATE_MB_PAT_RING,   38,    14,    60,     12,    2,    5 },
            { LATE_MB_PAT_FAN,    30,    14,    52,      7,    3,    3 },
            { LATE_MB_PAT_DASH,   32,    30,    52,      0,    4,    4 },
            // enraged
            { LATE_MB_PAT_RING,   32,    14,    44,     12,    3,    5 },
            { LATE_MB_PAT_DASH,   30,    32,    36,      0,    4,    4 },
            { LATE_MB_PAT_FAN,    30,    14,    36,      7,    3,    3 },
        },
    },
};
// Which type replaces the Warden Sentinel at each bosses_beaten value.
// 0xFF keeps that stage exactly as it was.
static const u8 late_mb_stage_type[9] = {
    0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0 /* Shadow Keep */,
    1 /* Golden Temple */, 2 /* Bloodmoon */, 3 /* Void Sanctum */,
};
// ========================================================================

// Sixteen headings clockwise from north, each about 2 px long.
static const i8 dir16_x[16] = { 0, 1, 2, 2, 2, 2, 2, 1, 0, -1, -2, -2, -2, -2, -2, -1 };
static const i8 dir16_y[16] = { -2, -2, -2, -1, 0, 1, 2, 2, 2, 2, 2, 1, 0, -1, -2, -2 };

u8 late_mb_live;
// Bits 0-6: end of the OAM run the last draw wrote (40 at most).
// LMB_ART_DIRTY: the Warden art sits in bank-1 OBJ 40..103 and 120..127.
// The Bloodmoon hydra keeps both Colossus poses at 40..87, and the stage OBJ
// identity is uploaded only when the stage changes, so the next room entry
// puts the stage's own boss art back (#1282). A bit, not a byte: WRAM is at
// its stack floor.
static u8 late_mb_oam_hi;
#define LMB_ART_DIRTY 0x80
void reaper_pose_load(u8 pose) BANKED;   // render/reaper_gen.c

extern u8 entity_oam_high;
extern u8 entity_anim_counter;

#define TIMER e->ai_data[1]
#define PHASE(e) ((e)->ai_data[4] & 3)

static u8 aim_dir16(const entity_t *e) {
    i16 dx = (i16)player.x - FIX8_TO_INT(e->x);
    i16 dy = (i16)player.y - FIX8_TO_INT(e->y);
    u8 ax = (u8)(dx < 0 ? -dx : dx), ay = (u8)(dy < 0 ? -dy : dy);
    u8 k;   // steps of 22.5 degrees from the x axis toward the y axis
    if ((u16)ay * 5u < ax) k = 0;
    else if ((u16)ay * 3u < (u16)ax * 2u) k = 1;
    else if ((u16)ay * 2u < (u16)ax * 3u) k = 2;
    else if (ay < (u16)ax * 5u) k = 3;
    else k = 4;
    if (dx >= 0) return (u8)(dy >= 0 ? 4 + k : 4 - k);
    return (u8)((dy >= 0 ? 12 - k : 12 + k) & 15);
}

static void fire(const entity_t *e, u8 dir, u8 speed, u8 dmg) {
    dir &= 15;
    projectile_spawn_enemy_v(FIX8_TO_INT(e->x) + 4, FIX8_TO_INT(e->y) + 4,
        (i8)((i16)dir16_x[dir] * speed / 2),
        (i8)((i16)dir16_y[dir] * speed / 2), dmg);
}

// #2100: the next pattern in the loop [first, end): any but the one just run,
// at random, so a Reaver no longer plays its three in the same order.
#define LATE_MB_DASH_HIT (RUN_IS_EASY() ? 1 : 2)
static u8 late_mb_next(u8 pi, u8 first, u8 end) {
    u8 n = (u8)(end - first), k;
    if (n < 2) return first;
    k = (u8)(pi - first + 1 + ((n > 2) ? (rng_next_u8() >> 7) : 0));
    if (k >= n) k = (u8)(k - n);
    return (u8)(first + k);
}

void late_miniboss_tick(entity_t *e) BANKED {
    const late_mb_type_t *t = &late_mb_types[e->ai_data[2] & 0x0F];
    u8 pi = (u8)(e->ai_data[4] >> 2);
    const late_mb_pattern_t *p = &t->pattern[pi];
    u8 phase = PHASE(e);
    u8 k, first = 0, end = t->n_patterns;

    if (pi >= t->n_patterns) {
        first = t->n_patterns;
        end = (u8)(first + t->n_enrage);
    } else if (t->n_enrage && (u16)e->hp * 2u <= e->ai_data[6]) {
        // Half HP: whatever was running stops (a cancelled wind-up never
        // fires), the body roars, and the enraged loop takes over.
        pi = first = t->n_patterns;
        end = (u8)(first + t->n_enrage);
        p = &t->pattern[pi];
        phase = LATE_MB_PHASE_REST;
        TIMER = LATE_MB_ENRAGE_PAUSE;
        sfx_play(SFX_ROAR);
    }

    // #2100: the dash is the heavy blow. Its committed lane is told for the
    // whole wind-up; touching the body while it dashes costs LATE_MB_DASH_HIT
    // (2, 1 on Easy) more than its resting contact.
    e->damage = (phase == LATE_MB_PHASE_ACTIVE && p->kind == LATE_MB_PAT_DASH)
        ? (u8)(t->contact_dmg + LATE_MB_DASH_HIT) : t->contact_dmg;
    if (phase == LATE_MB_PHASE_REST) {
        boss_motion_tick(e);            // the Sentinel's own pursuit walk
        if (TIMER) TIMER--;
        else {
            phase = LATE_MB_PHASE_WINDUP;
            TIMER = p->windup;
            // A dash commits to its lane now, so the tell shows where it
            // will go and a sidestep beats it.
            k = aim_dir16(e);
            if (p->kind == LATE_MB_PAT_DASH) k = (u8)((k + 2) & 0x0C);
            e->ai_data[5] = k;
            sfx_play(SFX_TICK);
        }
    } else if (phase == LATE_MB_PHASE_WINDUP) {
        // A fan keeps tracking; its markers show the current aim.
        if (p->kind == LATE_MB_PAT_FAN) e->ai_data[5] = aim_dir16(e);
        TIMER--;
        if ((TIMER & 15) == 8) sfx_play(SFX_TICK);
        if (!TIMER) {
            phase = LATE_MB_PHASE_ACTIVE;
            TIMER = p->active;
            // Commit the phase before the volley: spawning eight shots can
            // run past VBlank, and no frame may show shots mid wind-up.
            e->ai_data[4] = (u8)((pi << 2) | phase);
            e->sprite_tile = t->tile_strike;
            if (p->kind == LATE_MB_PAT_RING) {
                for (k = 0; k < p->shots; ++k)
                    fire(e, (u8)((u16)k * 16u / p->shots), p->speed, t->shot_dmg);
            } else if (p->kind == LATE_MB_PAT_FAN) {
                for (k = 0; k < p->shots; ++k)
                    fire(e, (u8)(e->ai_data[5] + k - (p->shots >> 1)),
                        p->speed, t->shot_dmg);
            }
            sfx_play(SFX_ROAR);
        }
    } else {
        u8 done = 0;
        if (p->kind == LATE_MB_PAT_DASH) {
            i8 sx = (i8)(dir16_x[e->ai_data[5] & 15] / 2);
            i8 sy = (i8)(dir16_y[e->ai_data[5] & 15] / 2);
            for (k = 0; k < p->speed; ++k)
                if (!enemy_try_step(e, sx, sy)) { done = 1; break; }
        }
        if (TIMER) TIMER--;
        if (!TIMER || done) {
            phase = LATE_MB_PHASE_REST;
            TIMER = p->cooldown;
            pi = late_mb_next(pi, first, end);
        }
    }
    e->ai_data[4] = (u8)((pi << 2) | phase);
    e->sprite_tile = phase == LATE_MB_PHASE_WINDUP ? t->tile_tell
        : phase == LATE_MB_PHASE_ACTIVE ? t->tile_strike : t->tile_idle;
    e->palette = (u8)(((phase == LATE_MB_PHASE_WINDUP && (TIMER & 4))
        ? t->pattern[pi].tell_pal
        : first ? t->enrage_pal : t->palette) | 0x08);
}

void late_miniboss_convert(void) BANKED {
    u8 i, type;
    late_mb_live = 0;
    i = late_mb_oam_hi & LMB_ART_DIRTY;
    late_mb_oam_hi = 0;                 // room entry cleared OAM 4..39
    // Bank 1 only: the bank-0 SPR_BOSS_BIG range may already hold this
    // room's return champion, uploaded before the spawns are repaired.
    // The hydra (stage index 7) and, since #1306, the tall Duskharrow
    // (stage index 5, bank-1 OBJ 40..59) are the late Colossi with bank-1
    // art. The Duskharrow's arrival fold rewrites its tiles anyway; the
    // reload keeps that from being load-bearing.
    if (i && run_state.bosses_beaten == 7) large_boss_load(7);
    else if (i && run_state.bosses_beaten == 5) reaper_pose_load(255);
    if (run_state.bosses_beaten >= 9) return;
    type = late_mb_stage_type[run_state.bosses_beaten];
    if (type == 0xFF || !run_state_is_miniboss()) return;
    for (i = 0; i < MAX_ENTITIES; ++i) {
        entity_t *e = &entities[i];
        const late_mb_type_t *t;
        if (!(e->flags & EF_ACTIVE) || e->type != ENT_ENEMY) continue;
        if (e->ai_data[0] == ENEMY_DREAD_BELL
            && e->ai_data[2] == ENEMY_AUX_BELLWARDEN) {
            // Stages 7-9 spawn their Warden as the Bellwarden. Rewrite it in
            // place as the Sentinel shell the table drives: same slot, same
            // apron, and no enemy_spawn (that would draw from the RNG).
            e->ai_data[0] = ENEMY_STONE_SENTINEL;
            e->flags &= (u8)~(EF_ELITE | EF_ALPHA | EF_RARE);
            e->ai_data[3] = 0;
            e->ai_data[7] = 0;
            e->state = 0;
            e->state_timer = 30;
            e->vx = e->vy = 0;
        } else if (e->ai_data[0] != ENEMY_STONE_SENTINEL || e->ai_data[3]
            || e->sprite_tile != SPR_BOSS) continue;
        t = &late_mb_types[type];
        e->hp = RUN_IS_EASY() ? (u8)((t->hp + 1) >> 1) : t->hp;
        e->damage = t->contact_dmg;
        e->hitbox = 0xFF;               // 15x15 core of the 32x32 body
        e->sprite_tile = t->tile_idle;
        e->palette = (u8)(t->palette | 0x08);
        e->ai_data[1] = t->first_delay;
        e->ai_data[2] = (u8)(LATE_MB_TAG | type);
        e->ai_data[4] = 0;
        e->ai_data[5] = 0;
        e->ai_data[6] = e->hp;
        late_miniboss_art_load(t->art);
        late_mb_oam_hi = LMB_ART_DIRTY;
        late_mb_live = (u8)(i + 1);
        return;
    }
}

void late_miniboss_art_refresh(void) BANKED {
    const entity_t *e;
    if (!late_mb_live) return;
    e = &entities[(u8)(late_mb_live - 1)];
    // A stale slot from the last room (this can run before the convert
    // step clears it): only a live tagged body reloads its art.
    if (!(e->flags & EF_ACTIVE) || e->type != ENT_ENEMY
        || e->ai_data[0] != ENEMY_STONE_SENTINEL
        || (e->ai_data[2] & 0xF0) != LATE_MB_TAG
        || (e->ai_data[2] & 0x0F) >= sizeof late_mb_types / sizeof late_mb_types[0])
        return;
    late_miniboss_art_load(late_mb_types[e->ai_data[2] & 0x0F].art);
    late_mb_oam_hi |= LMB_ART_DIRTY;
}

// ---- appended OAM: ring of the 32x32 body + wind-up markers ----
// The entity's own 16x16 draw shows the centre four tiles (and ticks the
// hit flash). The twelve ring tiles and up to four markers go after the
// entity range and after the bank-25 extras, below the fixed 35..39 slots.
#define LMB_CAP  35
#define LMB_NEED 16

static u8 lo;

static void put(i16 wx, i16 wy, u8 tile, u8 prop) {
    i16 ox = (i16)(wx - (i16)room_camera_x + 8);
    i16 oy = (i16)(wy - (i16)room_camera_y + 16);
    OAM_item_t *it;
    if (lo >= LMB_CAP) return;
    if (ox <= 0 || ox >= 168 || oy <= 0 || oy >= 160) return;
    it = &shadow_OAM[lo++];
    it->y = (u8)oy;
    it->x = (u8)ox;
    it->tile = tile;
    it->prop = prop;
}

static void marker(i16 cx, i16 cy, u8 dir, u8 dist, u8 pal) {
    dir &= 15;
    put(cx - 4 + (i16)dir16_x[dir] * dist, cy - 4 + (i16)dir16_y[dir] * dist,
        SPR_FX_IMPACT, pal);
}

void late_miniboss_draw(void) BANKED {
    static const u8 ring_c[12] = { 0, 1, 2, 3, 0, 3, 0, 3, 0, 1, 2, 3 };
    static const u8 ring_r[12] = { 0, 0, 0, 0, 1, 1, 2, 2, 3, 3, 3, 3 };
    // 1 + slot in the idle wingbeat's tile run, or 0: the outer columns.
    static const u8 flap_k[12] = { 1, 0, 0, 2, 3, 4, 5, 6, 7, 0, 0, 8 };
    entity_t *e = &entities[(u8)(late_mb_live - 1)];
    u8 start = entity_oam_high, k, live = 1;
    if (start < nm_xo_hi) start = nm_xo_hi;
    if (start < 4) start = 4;
    if (!(e->flags & EF_ACTIVE) || e->type != ENT_ENEMY || !e->hp
        || e->ai_data[0] != ENEMY_STONE_SENTINEL
        || (e->ai_data[2] & 0xF0) != LATE_MB_TAG) {
        late_mb_live = 0;
        live = 0;
    }
    lo = start;
    if (live) {
        i16 x = FIX8_TO_INT(e->x), y = FIX8_TO_INT(e->y);
        // A crowded scene borrows the top of the entity range on alternate
        // frames: the same fair flicker the allocator and extras use.
        if ((u8)(lo + LMB_NEED) > LMB_CAP)
            lo = (entity_anim_counter & 1) ? (u8)(LMB_CAP - LMB_NEED) : LMB_CAP;
        if ((e->flags & EF_ON_SCREEN) && !(e->ai_data[7] & 1)) {
            u8 t = (u8)(e->sprite_tile + 4), tile;
            // Resting: beat the wings on alternate 16-frame halves.
            u8 flap = (PHASE(e) == LATE_MB_PHASE_REST && (entity_anim_counter & 16))
                ? late_mb_types[e->ai_data[2] & 0x0F].tile_flap : 0;
            for (k = 0; k < 12; ++k) {
                tile = (flap && flap_k[k]) ? (u8)(flap + flap_k[k] - 1) : (u8)(t + k);
                put(x - 8 + (i16)(ring_c[k] << 3), y - 8 + (i16)(ring_r[k] << 3),
                    tile, e->palette);
            }
        }
        if (PHASE(e) == LATE_MB_PHASE_WINDUP && (e->flags & EF_ON_SCREEN)) {
            const late_mb_pattern_t *p = &late_mb_types[e->ai_data[2] & 0x0F]
                .pattern[e->ai_data[4] >> 2];
            u8 d = e->ai_data[5];
            u8 beat = (u8)((TIMER >> 2) & 3);
            x += 8;
            y += 8;
            if (p->kind == LATE_MB_PAT_DASH) {
                // Runway down the lane it is about to charge.
                for (k = 0; k < 3; ++k)
                    marker(x, y, d, (u8)(12 + k * 6 + beat), p->tell_pal);
            } else if (p->kind == LATE_MB_PAT_RING) {
                // Sparks all round, alternating between the two shot sets.
                for (k = 0; k < 4; ++k)
                    marker(x, y, (u8)(k * 4 + ((beat & 1) ? 2 : 0)),
                        11, p->tell_pal);
            } else {
                // One spark on each heading of the fan, tracking the hero.
                for (k = 0; k < 3; ++k)
                    marker(x, y, (u8)(d + k - 1), 12, p->tell_pal);
            }
        }
    }
    k = lo;
    while (k < (u8)(late_mb_oam_hi & ~LMB_ART_DIRTY)) shadow_OAM[k++].y = 0;
    late_mb_oam_hi = (u8)((late_mb_oam_hi & LMB_ART_DIRTY)
        | ((lo > start || live) ? lo : 0));
}

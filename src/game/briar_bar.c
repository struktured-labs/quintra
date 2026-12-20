#pragma bank 50   /* pinned: banks 1-31 are full; 51 (briar_crown.c) is shared */
// Briar Crown's boss bar v2 pieces (#1579). See briar_bar.h and
// docs/superpowers/specs/2026-12-19-boss-bar-v2.md.
#include <gb/gb.h>

#include "audio/boss_voice.h"
#include "audio/sfx.h"
#include "core/types.h"
#include "game/boss_doom.h"
#include "game/boss_phase.h"
#include "game/briar_bar.h"
#include "game/briar_crown.h"
#include "game/enemy_ai.h"
#include "game/entity.h"
#include "game/fight_relief.h"
#include "game/player.h"
#include "game/room.h"
#include "game/run_state.h"
#include "game/spawn_reach.h"
#include "render/hud.h"
#include "render/tiles.h"
#include "generated/enemies.h"

u8 bb_force;
u8 bb_dooms;
u8 bb_rose_tx[2], bb_rose_ty[2];
u8 bb_phase[BB_CREEPS];
u8 bb_side[BB_CREEPS];
u8 bb_creep_t;
static u8 bb_constricts;
static u8 bb_room;                // the arena this fight was set up in
static u8 bb_add_t;
static u8 bb_a0[BB_CREEPS];      // first cell along the wall
static u8 bb_deep[BB_CREEPS];    // rows (or columns) out from the wall
static u8 bb_t[BB_CREEPS];
static u8 bb_cur[BB_CREEPS];     // the cell job's cursor (cells, wall first)
static u8 bb_mask[BB_CREEPS][8]; // cells this band painted (60 bits)

#define EASY RUN_IS_EASY()
#define LONG(n) (EASY ? (u8)((n) + ((n) >> 1)) : (u8)(n))
#define AT_W ((u8)(room_world_width >> 3))
#define AT_H ((u8)(room_world_height >> 3))
#define JOB 4                    // cells a tick: the S2 fps floor (#1579)
#define JOB_RESTORE 2            // room_floor_cell is dearer: fewer a tick
#define ATTR_DRY  (0 | 0x08)     // floor palette, VRAM bank 1 (BR_ATTR_DEAD)
#define ATTR_LIVE (6 | 0x08)     // hedge palette, VRAM bank 1 (BR_ATTR_BUD)

// ------------------------------------------------------------ cells

static void poke(u8 bank, u8 x, u8 y, u8 v) {
    volatile u8 *p = (volatile u8 *)(0x9800u
        + ((u16)ROOM_BG_MAP_Y(y) << 5) + ROOM_BG_MAP_X(x));
    __critical {
        VBK_REG = bank;
        while (STAT_REG & 2) ;
        *p = v;
        VBK_REG = 0;
    }
}

static u8 peek(u8 bank, u8 x, u8 y) {
    volatile u8 *p = (volatile u8 *)(0x9800u
        + ((u16)ROOM_BG_MAP_Y(y) << 5) + ROOM_BG_MAP_X(x));
    u8 v;
    __critical {
        VBK_REG = bank;
        while (STAT_REG & 2) ;
        v = *p;
        VBK_REG = 0;
    }
    return v;
}

// Plain floor as drawn: bank-0 tile on the floor palette (not hedge, a bud,
// a rose or a wall).
static u8 plain_floor(u8 x, u8 y) {
    return (peek(1, x, y) & 0x0F) == BGPAL_FLOOR;
}

static void hurt(void) {
    u8 taken;
    if (player.iframes || player.shield_timer) return;
    taken = fight_colossus_soak(BR_HIT);
    player.hp = player.hp > taken ? (u8)(player.hp - taken) : 0;
    player.iframes = EASY ? 150 : 36;
    fight_hurt_feedback(taken, SFX_HURT);   // #1645: 0 is a block
}

// ------------------------------------------------------------ Bramble Creep

static u8 band_cells(u8 k) { return (u8)(bb_deep[k] * BB_CREEP_ALONG); }

// Cell i of band k, wall first: depth i / ALONG out from the wall.
static void band_cell(u8 k, u8 i, u8 *x, u8 *y) {
    u8 d = (u8)(i / BB_CREEP_ALONG), a = (u8)(bb_a0[k] + i % BB_CREEP_ALONG);
    switch (bb_side[k]) {
        case 0: *x = a; *y = (u8)(1 + d); break;
        case 1: *x = a; *y = (u8)(AT_H - 2 - d); break;
        case 2: *x = (u8)(1 + d); *y = a; break;
        default: *x = (u8)(AT_W - 2 - d); *y = a; break;
    }
}

static u8 mask_get(u8 k, u8 i) { return (u8)(bb_mask[k][i >> 3] & (1 << (i & 7))); }

// Paint (or recolour) one cell of band k; restore puts the floor back.
static void band_job(u8 k, u8 i, u8 phase) {
    u8 x, y, t, a;
    band_cell(k, i, &x, &y);
    if (phase == BBC_WARN) {
        // Bare floor only (palette 0, no flips), so the floor comes back
        // as tile + 0 without room_floor_cell's full render (#1579 fps).
        if (peek(1, x, y)) return;          // hedge, bud, rose: all bank 1
        bb_mask[k][i >> 3] |= (u8)(1 << (i & 7));
        poke(0, x, y, (u8)(BR_T_DEAD + (u8)((x + y) % 3)));
        poke(1, x, y, ATTR_DRY);
    } else if (!mask_get(k, i)) {
        return;
    } else if (phase == BBC_GROW) {
        poke(1, x, y, ATTR_LIVE);
    } else {
        bb_mask[k][i >> 3] &= (u8)~(1 << (i & 7));
        // Still our twig? The hedge may have drawn over it since (its live
        // tiles are others; a withered twig looks the same and goes too).
        t = peek(0, x, y);
        if (t < BR_T_DEAD || t > BR_T_DEAD + 2) return;
        if (x < ROOM_W) t = room_tilemap[y][x];
        else room_floor_cell(x, y, &t, &a);  // the far chamber: a formula
        poke(0, x, y, t);
        poke(1, x, y, 0);
    }
}

// The hero's cell index in band k, 0xFF outside it.
static u8 hero_in_band(u8 k) {
    u8 hx = (u8)((player.x + 8) >> 3), hy = (u8)((player.y + 12) >> 3);
    u8 d, a;
    switch (bb_side[k]) {
        case 0: d = (u8)(hy - 1); a = hx; break;
        case 1: d = (u8)(AT_H - 2 - hy); a = hx; break;
        case 2: d = (u8)(hx - 1); a = hy; break;
        default: d = (u8)(AT_W - 2 - hx); a = hy; break;
    }
    if (d >= bb_deep[k] || a < bb_a0[k] || a >= (u8)(bb_a0[k] + BB_CREEP_ALONG)) return 0xFF;
    return (u8)(d * BB_CREEP_ALONG + (u8)(a - bb_a0[k]));
}

static void creep_start(u8 k, u8 side) {
    u8 hx = (u8)((player.x + 8) >> 3), hy = (u8)((player.y + 12) >> 3);
    u8 along = side < 2 ? AT_W : AT_H, h = side < 2 ? hx : hy, d, i;
    if (side == 0) d = (u8)(hy - 1);
    else if (side == 1) d = (u8)(AT_H - 2 - hy);
    else if (side == 2) d = (u8)(hx - 1);
    else d = (u8)(AT_W - 2 - hx);
    d = (u8)(d + 2);                         // past the hero by a row
    if (d > BB_CREEP_DEEP) d = BB_CREEP_DEEP;
    if (d < 3) d = 3;
    bb_side[k] = side;
    bb_deep[k] = d;
    bb_a0[k] = h > (BB_CREEP_ALONG / 2 + 1) ? (u8)(h - BB_CREEP_ALONG / 2) : 1;
    if ((u8)(bb_a0[k] + BB_CREEP_ALONG) > (u8)(along - 1))
        bb_a0[k] = (u8)(along - 1 - BB_CREEP_ALONG);
    for (i = 0; i < 8; ++i) bb_mask[k][i] = 0;
    bb_phase[k] = BBC_WARN;
    bb_t[k] = LONG(BB_CREEP_WARN);
    bb_cur[k] = 0;
}

// The wall nearest the hero, and in Act IV the next nearest too.
static void creep(void) {
    u8 hx = (u8)((player.x + 8) >> 3), hy = (u8)((player.y + 12) >> 3);
    u8 dist[4], s, best = 0, next = 0xFF;
    dist[0] = hy; dist[1] = (u8)(AT_H - 1 - hy);
    dist[2] = hx; dist[3] = (u8)(AT_W - 1 - hx);
    for (s = 1; s < 4; ++s) if (dist[s] < dist[best]) best = s;
    for (s = 0; s < 4; ++s)
        if (s != best && (next == 0xFF || dist[s] < dist[next])) next = s;
    creep_start(0, best);
    if (boss_act >= 3) creep_start(1, next);
    sfx_play(SFX_TICK);
}

static u8 creep_odd;

static void creep_tick(void) {
    u8 k, n, i, step, work;
    // Cell work on every other frame only: the S2 fps floor (#1579).
    work = (creep_odd ^= 1);
    for (k = 0; k < BB_CREEPS; ++k) {
        u8 ph = bb_phase[k];
        if (ph == BBC_NONE) continue;
        n = band_cells(k);
        if (!work) {
            /* the clocks and the bite still run */
        } else if (ph == BBC_RECEDE) {
            for (step = 0; step < JOB_RESTORE && bb_cur[k]; ++step)
                band_job(k, --bb_cur[k], BBC_RECEDE);
            if (!bb_cur[k]) bb_phase[k] = BBC_NONE;
        } else if (bb_cur[k] < n) {
            // The twigs (then the thorns) grow from the wall, JOB cells a tick.
            for (step = 0; step < JOB && bb_cur[k] < n; ++step)
                band_job(k, bb_cur[k]++, ph);
        }
        if (bb_t[k]) bb_t[k]--;
        if (ph == BBC_WARN && !bb_t[k] && bb_cur[k] >= n) {
            bb_phase[k] = BBC_GROW;
            bb_cur[k] = 0;
            sfx_play(SFX_WEAK);
        } else if (ph == BBC_GROW && bb_cur[k] >= n) {
            bb_phase[k] = BBC_HOLD;
            bb_t[k] = BB_CREEP_HOLD;
        } else if (ph == BBC_HOLD && !bb_t[k]) {
            bb_phase[k] = BBC_RECEDE;
            bb_cur[k] = n;
        }
        // Live thorns: the grown cells bite (GROW: those behind the front).
        if (ph == BBC_GROW || ph == BBC_HOLD) {
            i = hero_in_band(k);
            if (i != 0xFF && mask_get(k, i) && (ph == BBC_HOLD || i < bb_cur[k])) hurt();
        }
    }
}

static void creeps_recede(void) {
    u8 k;
    for (k = 0; k < BB_CREEPS; ++k) {
        if (bb_phase[k] == BBC_NONE || bb_phase[k] == BBC_RECEDE) continue;
        bb_phase[k] = BBC_RECEDE;
        bb_cur[k] = band_cells(k);
    }
}

static void creeps_now(void) {
    u8 k;
    for (k = 0; k < BB_CREEPS; ++k) {
        if (bb_phase[k] == BBC_NONE) continue;
        if (bb_phase[k] != BBC_RECEDE) bb_cur[k] = band_cells(k);
        while (bb_cur[k]) band_job(k, --bb_cur[k], BBC_RECEDE);
        bb_phase[k] = BBC_NONE;
    }
}

// ------------------------------------------------------------ Budlings

static void clear_adds(void) {
    u8 i;
    entity_t *e = entities;
    for (i = 0; i < MAX_ENTITIES; ++i, ++e)
        if (e->type == ENT_ENEMY && (e->flags & EF_ACTIVE)
            && e->ai_data[0] == ENEMY_BRAMBLE_SPRITE) {
            fx_spawn(SPR_FX_IMPACT, 3, e->x, e->y, 10);
            entity_kill(i);
        }
}

// Acts II and III: a seed pod drops from an old stretch of hedge away from
// the hero and a Bramble Sprite hatches there, two at most.
static void budlings(void) {
    u8 i, alive = 0, lim;
    entity_t *e;
    if (++bb_add_t < BB_ADD_EVERY) return;
    bb_add_t = 0;
    for (i = 0, e = entities; i < MAX_ENTITIES; ++i, ++e)
        if (e->type == ENT_ENEMY && (e->flags & EF_ACTIVE)
            && e->ai_data[0] == ENEMY_BRAMBLE_SPRITE) alive++;
    if (alive >= BB_ADDS) return;
    lim = serpent_tail_visible;
    if (br_wither < lim) lim = br_wither;
    for (i = 16; i < lim && i < SERPENT_TAIL_POINTS; i += 4) {
        u8 x = serpent_tail_x[i], y = serpent_tail_y[i], idx;
        i16 dx = (i16)x - (i16)(player.x + 8), dy = (i16)y - (i16)(player.y + 12);
        if (dx > -48 && dx < 48 && dy > -48 && dy < 48) continue;
        tiles_load_bramble_sprite();
        idx = enemy_spawn(ENEMY_BRAMBLE_SPRITE, (u8)(x >> 3), (u8)(y >> 3));
        if (idx == 0xFF) return;
        entities[idx].hp = EASY ? 4 : 8;
        fx_spawn(SPR_SHIELD_AURA, 6, (i16)x - 8, (i16)y - 8, 20);
        return;
    }
}

// ------------------------------------------------------------ Crown of Thorns

void briar_bar_reset(void) BANKED {
    u8 k;
    boss_doom_reset();
    bb_room = run_state.room_counter;
    bb_dooms = bb_constricts = bb_add_t = 0;
    bb_creep_t = BB_CREEP_EVERY;
    for (k = 0; k < BB_CREEPS; ++k) bb_phase[k] = BBC_NONE;
}

void briar_bar_act(void) BANKED {
    boss_doom_cancel();
    creeps_recede();
    clear_adds();
    bb_dooms = bb_constricts = 0;
}

// Acts II and III erupt once, Act IV twice: on the second constrict of the
// act and, in Act IV, the sixth.
u8 briar_bar_doom_due(void) BANKED {
    if (!boss_act || bb_force == 0xFF) return 0;   // 0xFF: the older moves' tests
    if (bb_force) { bb_force = 0; return 1; }
    if (bb_dooms >= (boss_act >= 3 ? 2 : 1)) return 0;
    return ++bb_constricts == (u8)(2 + bb_dooms * 4);
}

// Band k's rectangle (tiles).
static void band_rect(u8 k, u8 *x, u8 *y, u8 *w, u8 *h) {
    u8 d = bb_deep[k];
    if (bb_side[k] < 2) {
        *x = bb_a0[k]; *w = BB_CREEP_ALONG; *h = d;
        *y = bb_side[k] == 0 ? 1 : (u8)(AT_H - 1 - d);
    } else {
        *y = bb_a0[k]; *h = BB_CREEP_ALONG; *w = d;
        *x = bb_side[k] == 2 ? 1 : (u8)(AT_W - 1 - d);
    }
}

static u8 rects_meet(u8 ax, u8 ay, u8 aw, u8 ah, u8 bx, u8 by, u8 bw, u8 bh) {
    return ax < (u8)(bx + bw) && bx < (u8)(ax + aw) && ay < (u8)(by + bh) && by < (u8)(ay + ah);
}

// A 3x3 patch of plain floor, clear of the bands, and out of reach of the
// crown and the hedge through the whole omen (#1622): the hero is spared
// with their feet on the patch, so no feet point on it may be touched.
static u8 patch_clear(entity_t *e, u8 tx, u8 ty) {
    u8 x, y, k, lim, bx, by, bw, bh;
    // The crown holds still in its omen. Its body is its hitbox (combat's
    // aabb_overlap_player: the Briar skin is not a large_boss_contact one),
    // met by the hero's 6x6 box around the feet point for feet at
    // x-2..x+w+2, y-2..y+h+2. The arena keeps it off the edges.
    u8 cx = (u8)((u8)(e->x - 2) >> 3), cy = (u8)((u8)(e->y - 2) >> 3);
    if (rects_meet(tx, ty, BB_ROSE, BB_ROSE, cx, cy,
                   (u8)(((u8)(e->x + (e->hitbox >> 4) + 2) >> 3) - cx + 1),
                   (u8)(((u8)(e->y + (e->hitbox & 15) + 2) >> 3) - cy + 1)))
        return 0;
    for (k = 0; k < BB_CREEPS; ++k) {
        if (bb_phase[k] == BBC_NONE) continue;
        band_rect(k, &bx, &by, &bw, &bh);
        if (rects_meet(tx, ty, BB_ROSE, BB_ROSE, bx, by, bw, bh)) return 0;
    }
    // A segment lashes a feet point up to one tile past its own
    // (serpent_tail_contact: within 7 px of the tile's centre), the tip
    // (index visible) included. A withered one regrows within the omen
    // until Act IV, so it counts until then.
    lim = serpent_tail_visible;
    if (boss_act >= BR_ACT_WITHER && br_wither <= lim) lim = (u8)(br_wither - 1);
    for (k = 0; k <= lim && k < SERPENT_TAIL_POINTS; ++k) {
        u8 sx = (u8)((serpent_tail_x[k] >> 3) + 1 - tx), sy = (u8)((serpent_tail_y[k] >> 3) + 1 - ty);
        if (sx < BB_ROSE + 2 && sy < BB_ROSE + 2) return 0;
    }
    for (y = ty; y < (u8)(ty + BB_ROSE); ++y)
        for (x = tx; x < (u8)(tx + BB_ROSE); ++x)
            if (!plain_floor(x, y)) return 0;
    return 1;
}

static u8 tile_dist(u8 ax, u8 ay, u8 bx, u8 by) {
    return (u8)((ax > bx ? ax - bx : bx - ax) + (ay > by ? ay - by : by - ay));
}

u8 briar_bar_doom_begin(entity_t *e) BANKED {
    u8 hx = (u8)((player.x + 8) >> 3), hy = (u8)((player.y + 12) >> 3);
    u8 x, y, d, c, best = 0xFF, far = 0, n = 0;
    u8 ok[8] = { 0, 0, 0, 0, 0, 0, 0, 0 };
    // The roses open on the nearest clear floor at least five steps from
    // the hero (so the omen asks for a move), and on the clear floor
    // farthest from that one. Candidates on a 3-tile grid, 64 at most.
    for (c = 0, y = 2; (u8)(y + BB_ROSE) < AT_H; y += 3)
        for (x = 2; (u8)(x + BB_ROSE) < AT_W && c < 64; x += 3, ++c) {
            if (!patch_clear(e, x, y)) continue;
            ok[c >> 3] |= (u8)(1 << (c & 7));
            d = tile_dist((u8)(x + 1), (u8)(y + 1), hx, hy);
            if (d < 5) d = (u8)(d + 40);     // too near: a last resort
            if (d < best) { best = d; bb_rose_tx[0] = x; bb_rose_ty[0] = y; }
        }
    if (best == 0xFF) {
        // No patch out of reach: the eruption waits for the next constrict.
        if (bb_constricts == (u8)(2 + bb_dooms * 4)) bb_constricts--;
        return 0;
    }
    for (c = 0, y = 2; (u8)(y + BB_ROSE) < AT_H; y += 3)
        for (x = 2; (u8)(x + BB_ROSE) < AT_W && c < 64; x += 3, ++c) {
            if (!(ok[c >> 3] & (1 << (c & 7)))) continue;
            d = tile_dist(x, y, bb_rose_tx[0], bb_rose_ty[0]);
            if (d > far) { far = d; bb_rose_tx[1] = x; bb_rose_ty[1] = y; n = 1; }
        }
    creeps_recede();
    clear_adds();
    boss_doom_safe(bb_rose_tx[0], bb_rose_ty[0], BB_ROSE, BB_ROSE);
    if (n && far >= BB_ROSE) boss_doom_safe(bb_rose_tx[1], bb_rose_ty[1], BB_ROSE, BB_ROSE);
    boss_doom_begin_len(BB_DOOM_OMEN);
    bb_dooms++;
    room_shake(2, 16);
    sfx_play(SFX_ROAR);
    boss_voice(1, BOSS_VOICE_PHASE);
    return 1;
}

void briar_bar_wilt(void) BANKED {
    if (!boss_doom_live()) return;
    boss_doom_cancel();
    room_shake(1, 10);
}

// The doom's state byte (boss_doom.c's D[0], SCRATCH_DOOM): read here so an
// idle fight frame makes no call into the doom.
#define DOOM_STATE (SCRATCH_DOOM[0])

u8 briar_bar_tick(entity_t *e) BANKED {
    u8 d = DOOM_STATE ? boss_doom_tick() : DOOM_IDLE;
    (void)e;
    if (bb_phase[0] | bb_phase[1]) creep_tick();
    if (DOOM_STATE == DOOM_OMEN || !boss_act || bb_force == 0xFF) return d;
    if (bb_phase[0] == BBC_NONE && bb_phase[1] == BBC_NONE) {
        if (bb_creep_t) bb_creep_t--;
        else {
            creep();
            bb_creep_t = boss_act >= 3 ? BB_CREEP_EVERY - 60 : BB_CREEP_EVERY;
        }
    }
    if (boss_act < 3) budlings();
    return d;
}

void briar_bar_repaint(void) BANKED {
    u8 k, i, n;
    if (bb_room != run_state.room_counter) return;
    boss_doom_repaint();
    // The arena redraw put the floor back: paint every band's cells again.
    for (k = 0; k < BB_CREEPS; ++k) {
        if (bb_phase[k] == BBC_NONE) continue;
        n = band_cells(k);
        for (i = 0; i < n; ++i) {
            u8 x, y;
            if (!mask_get(k, i)) continue;
            band_cell(k, i, &x, &y);
            if (bb_phase[k] == BBC_RECEDE && i >= bb_cur[k]) continue;
            poke(0, x, y, (u8)(BR_T_DEAD + (u8)((x + y) % 3)));
            poke(1, x, y, (bb_phase[k] == BBC_WARN || (bb_phase[k] == BBC_GROW && i >= bb_cur[k]))
                ? ATTR_DRY : ATTR_LIVE);
        }
    }
}

void briar_bar_off(void) BANKED {
    boss_doom_cancel_now();
    creeps_now();
    clear_adds();
}

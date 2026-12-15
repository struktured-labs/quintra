#pragma bank 37
// Pinned beside the Fold Star files: bank 36 has no room left for it,
// and autobank packed it into a bank that then fell under the floor.
// Fold Star laser (#263 slices 6-7; spec
// docs/superpowers/specs/2026-11-27-fractal-tendril-variants.md §3.9,
// option 1: BG-tile lanes).
//
// In a contraction that carries a laser, the star hunts for 24 frames,
// snaps to its cell and tells for 36 / 32 / 30 frames (N = 1 / 2 / 3):
// ghost dots on the exact lane cells, four pips on the firing directions,
// ticks. Then the four lanes burn for 12 / 16 / 20 frames, fade to ghost
// for 4 frames and clear. Attacks alternate: diagonal (an X, parallel to
// the tendrils), then cardinal (a +), then diagonal again.
//
// No new WRAM. The lanes use the Folding Star cell tiles the bloom
// uploads (the ghost bead for the tell, the straight and diagonal bands for
// the beam). Every lane cell is derived from the core cell, the direction
// bit and N, so the tell, the beam and the hit test read the same walk.
//
// The core cell the lanes are drawn from is kept in ai_data[4] / ai_data[6]
// (free on a Fold Star: [2]/[3] steer its expanded beat, [7] is the shared
// hit flash). A hit knocks a lasing star off its cell, and the lanes once
// stayed drawn from the old cell when it died there: a ghost band for the
// rest of the room (#1234). Now a tick that finds the core moved clears
// the lanes from the drawn cell and redraws them from the new one, and an
// abort clears from the drawn cell.
// Lane k changes on frame boundary + k, one lane a frame, and is hot
// exactly while it is drawn hot.
//
// One map effect at a time: a star tells or fires only while no other Fold
// Star is blooming or firing and no Leybeam is live, and a star does not
// bloom while another one fires (fold_laser_room_busy).
#include <gb/gb.h>

#include "audio/sfx.h"
#include "core/types.h"
#include "game/enemy_new_ai.h"
#include "game/entity.h"
#include "game/fold_depth.h"
#include "game/fold_laser.h"
#include "game/player.h"
#include "game/procgen.h"
#include "game/puzzle.h"
#include "game/room.h"
#include "game/run_state.h"
#include "render/hud.h"
#include "render/fold_art.h"
#include "render/tiles.h"
#include "content.h"

#define HUNT_FRAMES  24
#define FADE_FRAMES  4
#define LASER_PHASE  84   // the contracted phase with a laser (spec §3.9)

#define CELL_NONE  0
#define CELL_GHOST 1
#define CELL_HOT   2

// Indexed by N (1..3).
static const u8 tell_frames[4] = { 0, 36, 32, 30 };
static const u8 beam_frames[4] = { 0, 12, 16, 20 };
static const u8 lane_max[4]    = { 0, 5, 8, 12 };

// Lane k's unit step. Diagonal: NE, NW, SE, SW. Cardinal: N, E, S, W.
static const i8 diag_dx[4] = { 1, -1, 1, -1 };
static const i8 diag_dy[4] = { -1, -1, 1, 1 };
static const i8 card_dx4[4] = { 0, 1, 0, -1 };
static const i8 card_dy4[4] = { -1, 0, 1, 0 };
// Cell kinds: 1 horizontal, 2 vertical, 3 runs top-left to
// bottom-right, 4 the other diagonal.
static const u8 diag_kind[4] = { 4, 3, 3, 4 };
static const u8 card_kind[4] = { 2, 1, 2, 1 };

typedef struct {
    u8 tell;   // first tell frame (HUNT_FRAMES)
    u8 hot;    // first beam frame of lane 0
    u8 fade;   // first fade frame of lane 0
    u8 clear;  // lane 0 goes back to the room tile
    u8 done;   // every lane is clear
} laser_plan_t;

static u8 tell_len(u8 n) {
    u8 t = tell_frames[n];
    // Easy: the tell is 25% longer, Leybeam's rule.
    if (RUN_IS_EASY()) t = (u8)(t + (t >> 2));
    return t;
}

static void plan(u8 n, laser_plan_t *p) {
    p->tell = HUNT_FRAMES;
    p->hot = (u8)(HUNT_FRAMES + tell_len(n));
    p->fade = (u8)(p->hot + beam_frames[n]);
    p->clear = (u8)(p->fade + FADE_FRAMES);
    p->done = (u8)(p->clear + 4);
}

// The contracted phase with a laser: 84 frames (spec §3.9), longer only
// when an Easy tell would not fit.
static u8 phase_len(const laser_plan_t *p) {
    return (u8)(p->done + 2 > LASER_PHASE ? p->done + 2 : LASER_PHASE);
}

// Only plain floor carries a lane cell (the bloom's rule), so the restore
// is the room tile with its floor palette.
static u8 plain_floor(i16 tx, i16 ty) {
    u8 t;
    if (tx < 1 || ty < 1) return 0;
    if (tx >= (i16)((room_world_width >> 3) - 1)) return 0;
    if (ty >= (i16)((room_world_height >> 3) - 1)) return 0;
    if (room_puzzle_kind == PUZZLE_PHASE_GATE && (u8)ty == room_puzzle_visual_y)
        return 0;
    t = room_tile_at_px(tx << 3, ty << 3);
    return (t == BGT_FLOOR || t == BGT_FLOOR2 || t == BGT_FLOOR3) ? 1 : 0;
}

static void stamp(i16 tx, i16 ty, u8 st, u8 kind) {
    u8 tile, attr;
    u8 mx = ROOM_BG_MAP_X(tx), my = ROOM_BG_MAP_Y(ty);
    // #1291: every state is drawn on this cell's own floor palette; the
    // lane tiles are composed over the floor tile (render/fold_art.c).
    tile = room_tile_at_px(tx << 3, ty << 3);
    attr = PUZZLE_ATTR_OVERRIDE((u8)tx, (u8)ty, tile);
    if (attr == 0xFF) attr = BGPAL_FLOOR;
    if (st == CELL_HOT) tile = (u8)(BGT_COLOSSUS_VOID + kind);
    else if (st == CELL_GHOST) tile = BGT_COLOSSUS_VOID;
    // Art cells keep only the palette: a flip bit (the ferry belt's
    // FLOOR2) would mirror a vein off its hit band, and they live in bank 0.
    if (st != CELL_NONE) attr &= 0x07;
    VBK_REG = 0;
    set_bkg_tiles(mx, my, 1, 1, &tile);
    VBK_REG = 1;
    set_bkg_tiles(mx, my, 1, 1, &attr);
    VBK_REG = 0;
}

static i8 lane_dx(u8 card, u8 k) { return card ? card_dx4[k] : diag_dx[k]; }
static i8 lane_dy(u8 card, u8 k) { return card ? card_dy4[k] : diag_dy[k]; }

// Draw every cell of lane k in state st. The walk stops at the first cell
// that is not plain floor, so no live cell is ever off the map or on a wall.
static void paint_lane_from(entity_t *e, i16 tx, i16 ty, u8 k, u8 st) {
    u8 card = (u8)(e->ai_data[5] & FOLD_LASER_CARD), i, n = FOLD_DEPTH(e);
    i8 sx = lane_dx(card, k), sy = lane_dy(card, k);
    u8 kind = card ? card_kind[k] : diag_kind[k];
    for (i = 0; i < lane_max[n]; ++i) {
        tx += sx;
        ty += sy;
        if (!plain_floor(tx, ty)) return;
        stamp(tx, ty, st, kind);
    }
}

#define DRAWN_X(e) ((e)->ai_data[4])
#define DRAWN_Y(e) ((e)->ai_data[6])

// The lanes are drawn from the core cell in DRAWN_X / DRAWN_Y.
static void paint_lane(entity_t *e, u8 k, u8 st) {
    paint_lane_from(e, (i16)DRAWN_X(e), (i16)DRAWN_Y(e), k, st);
}

// Lane k's state on frame u, after the boundary + k repaints up to u.
static u8 lane_state(const laser_plan_t *p, u8 u, u8 k) {
    if (u >= (u8)(p->clear + k)) return CELL_NONE;
    if (u >= (u8)(p->fade + k)) return CELL_GHOST;
    if (u >= (u8)(p->hot + k)) return CELL_HOT;
    if (u >= (u8)(p->tell + k)) return CELL_GHOST;
    return CELL_NONE;
}

// #1234: a knockback moved the core off the cell its lanes are drawn from.
// Clear all four from the drawn cell first (a new lane can cross an old
// one), then draw them from the new cell as they stand on frame u.
static void follow_core(entity_t *e, const laser_plan_t *p, u8 u) {
    i16 cx = (i16)FIX8_TO_INT(e->x) >> 3, cy = (i16)FIX8_TO_INT(e->y) >> 3;
    u8 k;
    if (cx == (i16)DRAWN_X(e) && cy == (i16)DRAWN_Y(e)) return;
    for (k = 0; k < 4; ++k) paint_lane(e, k, CELL_NONE);
    DRAWN_X(e) = (u8)cx;
    DRAWN_Y(e) = (u8)cy;
    for (k = 0; k < 4; ++k) {
        u8 st = lane_state(p, u, k);
        if (st != CELL_NONE) paint_lane(e, k, st);
    }
}

// Is lane k's cell d (1-based) live, i.e. every cell from the core out to
// it plain floor? Same walk as paint_lane.
static u8 lane_reaches(entity_t *e, u8 k, u8 d) {
    u8 card = (u8)(e->ai_data[5] & FOLD_LASER_CARD), i;
    i8 sx = lane_dx(card, k), sy = lane_dy(card, k);
    i16 tx = (i16)FIX8_TO_INT(e->x) >> 3, ty = (i16)FIX8_TO_INT(e->y) >> 3;
    if (!d || d > lane_max[FOLD_DEPTH(e)]) return 0;
    for (i = 0; i < d; ++i) {
        tx += sx;
        ty += sy;
        if (!plain_floor(tx, ty)) return 0;
    }
    return 1;
}

static u8 on_vein(u8 kind, u8 relx, u8 rely) {
    i8 d;
    if (kind == 1) return (rely >= 2 && rely <= 5) ? 1 : 0;
    if (kind == 2) return (relx >= 2 && relx <= 5) ? 1 : 0;
    if (kind == 3) d = (i8)((i8)relx - (i8)rely);
    else d = (i8)((i8)relx + (i8)rely - 7);
    if (d < 0) d = (i8)-d;
    return d <= 1;
}

// Is pixel (px, py) on a hot lane cell at frame u?
static u8 sample_hot(entity_t *e, const laser_plan_t *p, u8 u, i16 px, i16 py) {
    i16 dx, dy;
    u8 card = (u8)(e->ai_data[5] & FOLD_LASER_CARD), k, d, kind;
    if (px < 0 || py < 0) return 0;
    dx = (px >> 3) - ((i16)FIX8_TO_INT(e->x) >> 3);
    dy = (py >> 3) - ((i16)FIX8_TO_INT(e->y) >> 3);
    if (dx < -12 || dx > 12 || dy < -12 || dy > 12) return 0;
    if (card) {
        if (dx == 0 && dy) { k = dy < 0 ? 0 : 2; d = (u8)(dy < 0 ? -dy : dy); }
        else if (dy == 0 && dx) { k = dx > 0 ? 1 : 3; d = (u8)(dx < 0 ? -dx : dx); }
        else return 0;
        kind = card_kind[k];
    } else {
        i16 ax = dx < 0 ? -dx : dx, ay = dy < 0 ? -dy : dy;
        if (!ax || ax != ay) return 0;
        k = (u8)((dx < 0 ? 1 : 0) | (dy > 0 ? 2 : 0));
        d = (u8)ax;
        kind = diag_kind[k];
    }
    // Lane k burns from hot + k to fade + k, the frames it is drawn hot.
    if (u < (u8)(p->hot + k) || u >= (u8)(p->fade + k)) return 0;
    if (!on_vein(kind, (u8)(px & 7), (u8)(py & 7))) return 0;
    return lane_reaches(e, k, d);
}

static u8 touches_player(entity_t *e, const laser_plan_t *p, u8 u) {
    i16 x = player.x, y = player.y;
    if (sample_hot(e, p, u, x + 8, y + 12)) return 1;
    if (sample_hot(e, p, u, x + 5, y + 10)) return 1;
    if (sample_hot(e, p, u, x + 11, y + 10)) return 1;
    if (sample_hot(e, p, u, x + 5, y + 14)) return 1;
    return sample_hot(e, p, u, x + 11, y + 14);
}

static u8 is_fold_star(entity_t *o) {
    return (u8)((o->flags & EF_ACTIVE) && o->type == ENT_ENEMY
        && o->ai_data[0] == ENEMY_FOLD_STAR);
}

u8 fold_laser_room_busy(entity_t *self) BANKED {
    u8 i;
    for (i = 0; i < MAX_ENTITIES; ++i) {
        entity_t *o = &entities[i];
        if (o == self || !is_fold_star(o)) continue;
        if (o->ai_data[5] & FOLD_LASING) return 1;
    }
    return 0;
}

// Any other map effect live: a Leybeam, or another star blooming or firing.
static u8 map_effect_busy(entity_t *self) {
    u8 i;
    if (leybeam_beam_live || leybeam_flush_pending) return 1;
    for (i = 0; i < MAX_ENTITIES; ++i) {
        entity_t *o = &entities[i];
        if (o == self || !is_fold_star(o)) continue;
        if (o->ai_data[5] & (FOLD_LASING | FOLD_BLOOMING)) return 1;
    }
    return 0;
}

void fold_laser_abort(entity_t *e) BANKED {
    u8 k;
    for (k = 0; k < 4; ++k) paint_lane(e, k, CELL_NONE);
    e->ai_data[5] &= (u8)~(FOLD_LASING | FOLD_LASER_PLAN);
}

u8 fold_laser_plan(entity_t *e) BANKED {
    u8 n = FOLD_DEPTH(e), fire;
    laser_plan_t p;
    e->ai_data[5] &= (u8)~(FOLD_LASER_PLAN | FOLD_LASING);
    if (!n) return 0;
    // Boss rooms own the colossus slots the lane art lives in.
    if (procgen_current_room_is_boss || run_state_was_cleared_boss()) return 0;
    if (n == 1 && RUN_IS_EASY()) return 0;   // Easy: no laser at N = 1
    fire = 1;
    if (n == 1 || RUN_IS_EASY()) {
        // Every second contraction; the first one hunts only.
        e->ai_data[5] ^= FOLD_LASER_ODD;
        fire = (u8)!(e->ai_data[5] & FOLD_LASER_ODD);
    }
    if (!fire) return 0;
    e->ai_data[5] |= FOLD_LASER_PLAN;
    plan(n, &p);
    return phase_len(&p);
}

static void pips(entity_t *e, u8 ttl) {
    i16 x = FIX8_TO_INT(e->x), y = FIX8_TO_INT(e->y);
    if (entity_free_slots() < 10) return;   // the lanes still tell
    if (e->ai_data[5] & FOLD_LASER_CARD) {
        fx_spawn(SPR_BULLET, 0x05, x, y - 6, ttl);
        fx_spawn(SPR_BULLET, 0x05, x + 6, y, ttl);
        fx_spawn(SPR_BULLET, 0x05, x, y + 6, ttl);
        fx_spawn(SPR_BULLET, 0x05, x - 6, y, ttl);
    } else {
        fx_spawn(SPR_BULLET, 0x05, x - 6, y - 6, ttl);
        fx_spawn(SPR_BULLET, 0x05, x + 6, y - 6, ttl);
        fx_spawn(SPR_BULLET, 0x05, x - 6, y + 6, ttl);
        fx_spawn(SPR_BULLET, 0x05, x + 6, y + 6, ttl);
    }
}

static void tick_sfx(entity_t *e, const laser_plan_t *p, u8 u) {
    // Diagonal: single ticks. Cardinal: double ticks, 4 frames apart.
    u8 d = (e->ai_data[5] & FOLD_LASER_CARD) ? 4 : 0;
    u8 a = p->tell, b = (u8)(p->hot - 16), c = (u8)(p->hot - 8);
    if (u == a || u == b || u == c) sfx_play(SFX_TICK);
    else if (d && (u == (u8)(a + d) || u == (u8)(b + d) || u == (u8)(c + d)))
        sfx_play(SFX_TICK);
}

u8 fold_laser_tick(entity_t *e, u8 left) BANKED {
    laser_plan_t p;
    u8 u;
    if (!(e->ai_data[5] & FOLD_LASER_PLAN)) return 0;
    plan(FOLD_DEPTH(e), &p);
    // ai_data[1] counts down from the phase length - 1 to 0.
    u = (u8)(phase_len(&p) - 1 - left);
    if (u < p.tell) return 0;
    if (u == p.tell) {
        i16 cx = (e->x + 4) >> 3, cy = (e->y + 4) >> 3;
        // One map effect at a time; out of bounds or blocked, the star
        // hunts through this contraction instead.
        if (map_effect_busy(e) || cx < 1 || cy < 1 || cx > 62 || cy > 62) {
            e->ai_data[5] &= (u8)~FOLD_LASER_PLAN;
            return 0;
        }
        e->x = (ppos_t)(cx << 3);
        e->y = (ppos_t)(cy << 3);
        DRAWN_X(e) = (u8)cx;
        DRAWN_Y(e) = (u8)cy;
        fold_art_load();             // lane cells, as the bloom (#1291)
        e->ai_data[5] |= FOLD_LASING;
        pips(e, (u8)(p.hot - p.tell));
    }
    if (!(e->ai_data[5] & FOLD_LASING)) return 0;
    // A Leybeam that locks while this laser is out owns the map: stop at
    // once. Its end redraws the whole room, which clears these lanes.
    if (leybeam_beam_live) {
        e->ai_data[5] &= (u8)~(FOLD_LASING | FOLD_LASER_PLAN);
        return 0;
    }
    follow_core(e, &p, u);
    tick_sfx(e, &p, u);
    if (u == p.hot) {
        sfx_play(SFX_ROAR);
        room_shake(1, 4);
    }
    {
        // Lane k repaints on boundary + k.
        if (u < (u8)(p.tell + 4)) paint_lane(e, (u8)(u - p.tell), CELL_GHOST);
        else if (u >= p.hot && u < (u8)(p.hot + 4))
            paint_lane(e, (u8)(u - p.hot), CELL_HOT);
        else if (u >= p.fade && u < (u8)(p.fade + 4))
            paint_lane(e, (u8)(u - p.fade), CELL_GHOST);
        else if (u >= p.clear && u < p.done) {
            paint_lane(e, (u8)(u - p.clear), CELL_NONE);
            if (u == (u8)(p.done - 1)) {
                // Done: the next attack turns the other way.
                e->ai_data[5] &= (u8)~(FOLD_LASING | FOLD_LASER_PLAN);
                e->ai_data[5] ^= FOLD_LASER_CARD;
                return 1;
            }
        }
    }
    if (u >= p.hot && u < (u8)(p.fade + 3)
        && player.iframes == 0 && player.hp && !death_timer
        && touches_player(e, &p, u)) {
        // Leybeam rule: one half-heart, ordinary i-frames, never the last.
        if (player.hp > 1) player.hp--;
        player.iframes = 20;
        hud_redraw_hp();
        sfx_play(SFX_HURT);
    }
    return 1;
}

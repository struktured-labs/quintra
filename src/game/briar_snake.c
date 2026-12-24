#pragma bank 16   /* pinned: banks 1-31 are full; 16 has the most room */
// Briar Crown's body (#1726): eat and grow, the wall, the bursts. See
// briar_snake.h.
#include <gb/gb.h>
#include "core/types.h"
#include "game/boss_doom.h"
#include "game/boss_phase.h"
#include "game/briar_crown.h"
#include "game/briar_snake.h"
#include "game/enemy_ai.h"
#include "game/entity.h"
#include "game/player.h"
#include "game/room.h"
#include "game/run_state.h"
#include "render/tiles.h"

#define GROW_EVERY   4      // ticks a segment
#define CUT_HOLD    60      // twigs lie this long, then crumble
#define GULP_STEP    3      // segments the bulge runs, every other tick
#define STRETCH_MAX  6
#define COIL_TICKS 120      // the constrict: most of a ring round the hero

u8 br_food_x, br_food_y;
u8 br_grow, br_gulp, br_wall, br_burst_t, br_stretch;
u8 br_snag_seg, br_snag_x, br_snag_y, br_lit_end;
u8 br_cue_n, br_cue_x[BR_CUES], br_cue_y[BR_CUES], br_cue_tile[BR_CUES];
static u8 pending;                    // grown once the bulge reaches the tip
static u8 clock, cut_t, burst_cd, lag, relax_t;
static u8 coil_x0, coil_x1, coil_y0, coil_y1, coil_leg, coil_far;
static u8 bump_t, spend_due;
static u8 scan;                       // the lane scan: px / 6, 0xFF done

// The opening's four meals (enemy_serpent.c's route) and the unwind's.
static const u8 open_x[4] = { 60, 76, 92, 36 };
static const u8 open_y[4] = { 88, 76, 68, 100 };
static const u8 turn_x[4] = { 36, 180, 180, 36 };
static const u8 turn_y[4] = { 28, 28, 100, 100 };

void briar_snake_reset(void) BANKED {
    br_food_x = br_food_y = br_grow = br_gulp = br_wall = br_burst_t = br_stretch = 0;
    br_snag_seg = br_snag_x = br_snag_y = br_lit_end = br_cue_n = 0;
    pending = clock = cut_t = lag = relax_t = coil_leg = bump_t = spend_due = 0;
    burst_cd = 120;
    scan = 0xFF;
}

static u8 live_len(void) {
    return br_wither <= serpent_tail_visible ? (u8)(br_wither - 1) : serpent_tail_visible;
}

static void touch_at(u8 seg) {
    u8 x, y;
    if (!seg || seg > SERPENT_TAIL_MAX) return;
    x = serpent_tail_x[seg] >> 3;
    y = serpent_tail_y[seg] >> 3;
    if (x >= 32 || y >= 17) return;
    serpent_body_touch[(u8)((y << 2) + (x >> 3))] |= (u8)(1 << (x & 7));
    serpent_body_dirty |= 2;                 // repaint it, no more
}

// ------------------------------------------------------------ eat and grow

static void food_place(entity_t *e) {
    u8 k;
    br_food_x = 0;
    if (boss_act >= BR_ACT_WITHER) return;    // the briar is spent
    if (e->state == 0) {
        k = e->ai_data[4];
        if (k >= 4) return;
        br_food_x = open_x[k];
        br_food_y = open_y[k];
    } else if (e->state == 2) {
        // It hunts again whenever it is short, but not with a full body or
        // while the meals it has eaten already make it whole.
        if ((u8)(live_len() + br_grow + pending) >= SERPENT_TAIL_MAX) return;
        k = (u8)e->vy & 3;
        br_food_x = turn_x[k];
        br_food_y = turn_y[k];
    }
}

void briar_snake_eat(entity_t *e, u8 n) BANKED {
    if (!br_food_x) return;
    briar_sparks(br_food_x, br_food_y, 4, SPR_FX_IMPACT, BR_FX_PAL);
    briar_sound(BRS_GULP);
    e->ai_data[7] = 8;
    pending = (u8)(pending + n);
    if (!br_gulp) br_gulp = 1;
    br_food_x = 0;
}

static void gulp_tick(void) {
    if (!br_gulp || (clock & 1)) return;
    touch_at(br_gulp);
    touch_at((u8)(br_gulp + 1));
    br_gulp = (u8)(br_gulp + GULP_STEP);
    if (br_gulp > live_len()) {
        br_gulp = 0;
        br_grow = (u8)(br_grow + pending);
        pending = 0;
        return;
    }
    touch_at(br_gulp);
    touch_at((u8)(br_gulp + 1));
}

// One segment: cut hedge greens again first, then the tail gets longer.
static void grow_tick(void) {
    if (!br_grow || (clock & (GROW_EVERY - 1))) return;
    if (boss_act >= BR_ACT_WITHER) { br_grow = 0; return; }
    br_grow--;
    if (br_wither <= serpent_tail_visible) {
        touch_at(br_wither);
        serpent_body_dirty = 1;
        br_wither++;
        if (br_wither > serpent_tail_visible) br_wither = 0xFF;
        return;
    }
    br_wither = 0xFF;
    if (serpent_tail_visible >= SERPENT_TAIL_MAX) { br_grow = 0; return; }
    serpent_tail_visible++;
    serpent_body_dirty = 1;
}

void briar_snake_cut(void) BANKED { cut_t = CUT_HOLD; }

// Cut hedge lies as twigs for a beat, then crumbles from the tip: the snake
// is really shorter. Act IV's dead half stays, dragging.
static void crumble_tick(void) {
    if (br_wither > serpent_tail_visible || boss_act >= BR_ACT_WITHER) return;
    if (cut_t) { cut_t--; return; }
    if (clock & 3) return;
    serpent_tail_visible--;
    serpent_body_dirty = 1;
    if (serpent_tail_visible < br_wither) br_wither = 0xFF;
}

void briar_snake_spend(void) BANKED { spend_due = 1; }

// Once an unwind, as soon as it costs the hero no opening: not while a fuse
// is lit, nor within BUD_ROOM of a ripe bud (a bud keeps its cell, so its
// segment number climbs as the trail runs on).
#define BUD_ROOM 16
static void spend_tick(entity_t *e) {
    u8 k, to = BR_SPENT_TO;
    if (!spend_due || e->state != 2) return;
    if (boss_act >= BR_ACT_WITHER || br_wither != 0xFF) { spend_due = 0; return; }
    if (br_burn_seg) return;
    for (k = 0; k < BR_BUDS; ++k)
        if (br_bud_phase[k] == BR_BUD_RIPE && (u8)(br_bud_seg[k] + BUD_ROOM) > to)
            to = (u8)(br_bud_seg[k] + BUD_ROOM);
    if (serpent_tail_visible < (u8)(to + 4)) return;
    spend_due = 0;
    for (k = to; k <= serpent_tail_visible; ++k) touch_at(k);
    serpent_body_dirty = 1;
    br_wither = to;
    cut_t = 24;
}

// ------------------------------------------------------------ the wall

static void wall_tick(entity_t *e) {
    u8 want = live_len() >= BR_WALL_LEN && !br_bloom && e->state < 5;
    // Open, tangled, in the Last Bloom or roaring its Doom, it goes slack:
    // the hero must be able to reach it, or a rose.
    if (want == br_wall) return;
    br_wall = want;
    serpent_body_harden(want);
    briar_sound(want ? BRS_HARD : BRS_SOFT);
}

static u8 live_cell(u8 x, u8 y) {
    if (x >= 32 || y >= 17) return 0;
    return serpent_body_live[(u8)((y << 2) + (x >> 3))] & (u8)(1 << (x & 7)) ? 1 : 0;
}

// Live cells under the hero's feet box (room_step.c's: x+2..13, y+8..15).
static u8 feet_on(i16 x, i16 y) {
    u8 a = (u8)((u16)(x + 2) >> 3), b = (u8)((u16)(x + 13) >> 3);
    u8 r = (u8)((u16)(y + 8) >> 3), s = (u8)((u16)(y + 15) >> 3), n = 0, c;
    for (; r <= s; ++r)
        for (c = a; c <= b; ++c) n = (u8)(n + live_cell(c, r));
    return n;
}

u8 briar_wall_blocks(i16 x, i16 y) BANKED {
    if (!serpent_tail_active) { br_wall = 0; return 0; }   // the fight is over
    if (!feet_on(x, y)) return 0;
    // The tail can come down on a hero (it hardens under one who crossed it
    // slack). On it already, they walk any way they like, lashed as ever: a
    // rule that only let them off by the shortest way pinned them where two
    // strands cross.
    if (feet_on(player.x, player.y)) return 0;
    if (!bump_t) {
        bump_t = 20;
        fx_spawn(SPR_FX_IMPACT, BR_FX_PAL, x + 4, y + 8, 6);
        briar_sound(BRS_BUMP);
    }
    return 1;
}

// ------------------------------------------------------------ bursts

u8 briar_snake_steps(entity_t *e) BANKED {
    u8 len;
    if (br_burst_t) {
        br_burst_t--;
        if (br_burst_t >= BR_BURST_RUN) return 0;          // coiled back
        return boss_act >= 2 ? 3 : 2;
    }
    if (burst_cd) { burst_cd--; return 1; }
    // The longer it is, the sooner the next one.
    len = live_len();
    burst_cd = (u8)(70 + ((SERPENT_TAIL_MAX - len) << 1) + (SERPENT_TAIL_MAX - len));
    if (len < 14) return 1;
    br_burst_t = BR_BURST_WIND + BR_BURST_RUN;
    e->ai_data[7] = BR_BURST_WIND;
    briar_sound(BRS_BURST);
    return 0;
}

// The trail took a new point. In a burst the neck pulls out thin and the tip
// holds its place; after it the body catches up.
void briar_snake_shift(void) BANKED {
    if (br_burst_t && br_burst_t < BR_BURST_RUN) {
        if (br_stretch < STRETCH_MAX) {
            br_stretch++;
            serpent_body_dirty = 1;          // the live map changed too
        }
        if (serpent_tail_visible < SERPENT_TAIL_MAX && br_wither == 0xFF
            && lag < STRETCH_MAX) {
            serpent_tail_visible++;
            serpent_body_dirty = 1;
            lag++;
        }
        relax_t = 6;
    }
    if (br_stretch) {
        touch_at(br_stretch);
        touch_at((u8)(br_stretch + 1));
    }
    if (br_gulp) {                       // it rides its segment
        touch_at(br_gulp);
        touch_at((u8)(br_gulp + 2));
    }
    if (br_burn_seg) {
        touch_at(br_burn_seg);
        touch_at((u8)(br_burn_seg + 1));
        touch_at((u8)(br_lit_end + 1));
    }
}

static void relax_tick(void) {
    if (br_burst_t || !(br_stretch | lag)) return;
    if (relax_t) { relax_t--; return; }
    relax_t = 1;
    if (br_stretch) {
        touch_at(br_stretch);
        serpent_body_dirty = 1;              // it is live hedge again
        br_stretch--;
    }
    if (lag) {
        lag--;
        if (br_wither == 0xFF && serpent_tail_visible > 3) {
            serpent_tail_visible--;
            serpent_body_dirty = 1;
        }
    }
}

// ------------------------------------------------------------ the coil

static u8 clamp(i16 v, u8 lo, u8 hi) {
    return v < lo ? lo : v > hi ? hi : (u8)v;
}

// Corner k of the ring, clockwise from the top left.
static u8 coil_tx(u8 k) { return (k == 1 || k == 2) ? coil_x1 : coil_x0; }
static u8 coil_ty(u8 k) { return k >= 2 ? coil_y1 : coil_y0; }

static void coil_start(entity_t *e) {
    u8 cx = (u8)(e->x + 12), cy = (u8)(e->y + 12);
    i16 hx = player.x + 8, hy = player.y + 12;
    coil_x0 = clamp(hx - 44, 22, (u8)(room_world_width - 74));
    coil_x1 = (u8)(clamp(hx + 44, 110, (u8)(room_world_width - 22)));
    coil_y0 = clamp(hy - 38, 22, 54);
    coil_y1 = clamp(hy + 38, 78, (u8)(room_world_height - 18));
    // The corner on the crown's side, so it never crosses the hero.
    coil_leg = cx < (u8)((coil_x0 >> 1) + (coil_x1 >> 1))
        ? (cy < (u8)((coil_y0 >> 1) + (coil_y1 >> 1)) ? 0 : 3)
        : (cy < (u8)((coil_y0 >> 1) + (coil_y1 >> 1)) ? 1 : 2);
    coil_far = 1;
}

static void coil_step(entity_t *e) {
    i16 dx = (i16)coil_tx(coil_leg) - (e->x + 12), dy = (i16)coil_ty(coil_leg) - (e->y + 12);
    i8 sx = dx > 0 ? 1 : dx < 0 ? -1 : 0, sy = dy > 0 ? 1 : dy < 0 ? -1 : 0;
    if ((sx && enemy_try_step(e, sx, 0)) || (sy && enemy_try_step(e, 0, sy))) return;
    // There (or walled off): on to the next corner.
    coil_leg = (u8)((coil_leg + 1) & 3);
    coil_far = 0;
}

u8 briar_snake_coil(entity_t *e) BANKED {
    u8 n;
    if (!e->state_timer) {              // the first tick (every entry zeroes it)
        e->state_timer = 1;
        coil_start(e);
        if ((u8)e->vx == 96) e->vx = COIL_TICKS;
    }
    n = coil_far || !boss_act ? 2 : 3;
    while (n--) coil_step(e);
    if (!((u8)e->vx & 15)) { e->ai_data[7] = 6; briar_sound(BRS_BUMP); }
    if ((u8)e->vx > 1) { e->vx--; return 0; }
    e->state_timer = 0;
    return 1;
}

// ------------------------------------------------------------ the snag mark

// While the lane is marked, look down it for the
// coil the dash will hit and light that stretch of briar. No mark: no snag.


static void touch_mark(void) {
    u8 x, y, at;
    if (!br_snag_seg) return;
    // The mark is three segments, so within one cell. Hedge cells only: a
    // touched floor cell is redrawn as floor, over the rose patches.
    for (y = (u8)(br_snag_y - 1); y != (u8)(br_snag_y + 2); ++y)
        for (x = (u8)(br_snag_x - 1); x != (u8)(br_snag_x + 2); ++x) {
            if (x >= 32 || y >= 17) continue;
            at = (u8)((y << 2) + (x >> 3));
            if (!(serpent_body_cells[at] & (u8)(1 << (x & 7)))) continue;
            serpent_body_touch[at] |= (u8)(1 << (x & 7));
            serpent_body_dirty |= 2;
        }
}

void briar_snag_unmark(void) BANKED {
    touch_mark();
    br_snag_seg = 0;
    scan = 0xFF;
}

// A live segment under the crown at (x, y) that is old hedge by then: the
// trail runs on `run` segments while the crown gets there.
static u8 snag_at(u8 x, u8 y, u8 run) {
    u8 i, lim = serpent_tail_visible;
    if (br_wither < lim) lim = br_wither;
    if (lim <= run) return 0;
    lim = (u8)(lim - run);
    i = run > SNAG_BEHIND ? 1 : (u8)(SNAG_BEHIND + 1 - run);
    if (i <= br_stretch) i = (u8)(br_stretch + 1);
    for (; i < lim && i < SERPENT_TAIL_POINTS; ++i)
        if ((u8)(serpent_tail_x[i] - x) < 32 && (u8)(serpent_tail_y[i] - y) < 24)
            return i;
    return 0;
}

static void scan_step(entity_t *e, u8 dir) {
    i16 x, y;
    u8 off, seg;
    if (scan == 0xFF) return;
    off = (u8)(15 + scan * 6);
    scan++;
    x = e->x + dir8_dx[dir] * (i16)off;
    y = e->y + dir8_dy[dir] * (i16)off;
    // Where the arena stops the dash (enemy_try_step), or the lane is done.
    if (scan > 38 || x < 8 || y < 8 || x + 14 >= (i16)room_world_width
        || y + 14 >= (i16)room_world_height) { scan = 0xFF; return; }
    // A diagonal step moves both axes, and the trail counts both.
    seg = snag_at((u8)x, (u8)y, (u8)((dir & 1 ? off + off : off) >> 3));
    if (!seg) return;
    scan = 0xFF;
    br_snag_seg = seg;
    br_snag_x = serpent_tail_x[seg] >> 3;
    br_snag_y = serpent_tail_y[seg] >> 3;
    touch_mark();
    briar_sparks(serpent_tail_x[seg], serpent_tail_y[seg], 4, SPR_FX_IMPACT, BR_FX_PAL);
    briar_sound(BRS_ARMED);
}

void briar_snag_scan_start(void) BANKED { scan = 0; }

// Two steps a tick reach across the arena within the shortest tell.
void briar_snag_scan(entity_t *e, u8 dir) BANKED {
    scan_step(e, dir);
    scan_step(e, dir);
}

// ------------------------------------------------------------ cue cells

static void cue(u8 seg, u8 tile) {
    if (!seg || br_cue_n >= BR_CUES || seg > serpent_tail_visible) return;
    br_cue_x[br_cue_n] = serpent_tail_x[seg] >> 3;
    br_cue_y[br_cue_n] = serpent_tail_y[seg] >> 3;
    br_cue_tile[br_cue_n++] = tile;
}

void briar_cues_build(void) BANKED {
    u8 k;
    br_cue_n = 0;
    if (br_snag_seg) {
        // By place, not by segment: the trail runs on under the mark.
        for (k = 0; k < 3; ++k) {
            br_cue_x[k] = br_snag_x;
            br_cue_y[k] = br_snag_y;
            br_cue_tile[k] = BR_T_KNOT;
        }
        // The marked cell and its two neighbours along the hedge.
        for (k = 1; k <= serpent_tail_visible; ++k)
            if ((u8)(serpent_tail_x[k] >> 3) == br_snag_x
                && (u8)(serpent_tail_y[k] >> 3) == br_snag_y) {
                if (k > 1) {
                    br_cue_x[1] = serpent_tail_x[(u8)(k - 1)] >> 3;
                    br_cue_y[1] = serpent_tail_y[(u8)(k - 1)] >> 3;
                }
                if (k < serpent_tail_visible) {
                    br_cue_x[2] = serpent_tail_x[(u8)(k + 1)] >> 3;
                    br_cue_y[2] = serpent_tail_y[(u8)(k + 1)] >> 3;
                }
                break;
            }
        br_cue_n = 3;
    }
    if (br_burn_seg) {
        cue(br_burn_seg, BR_T_LIT_HEAD);
        for (k = (u8)(br_burn_seg + 1); k <= br_lit_end; ++k) cue(k, BR_T_LIT);
    }
    if (br_gulp) { cue(br_gulp, BR_T_GULP); cue((u8)(br_gulp + 1), BR_T_GULP); }
    for (k = 1; k <= br_stretch; ++k) cue(k, BR_T_VINE);
}

// ------------------------------------------------------------ the tick

void briar_snake_tick(entity_t *e) BANKED {
    clock++;
    if (bump_t) bump_t--;
    // A burst ends with the hunt: the coil's ring has no stretched gap in it.
    if (e->state != 0 && e->state != 2) br_burst_t = 0;
    if (!e->x_pad) {                    // held through an act change
        gulp_tick();
        grow_tick();
        crumble_tick();
        relax_tick();
        spend_tick(e);
    }
    if (entity_anim_counter & 1) return;     // the rest runs every other tick
    wall_tick(e);
    food_place(e);
    briar_fx_tick(e);
}

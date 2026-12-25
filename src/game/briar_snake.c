#pragma bank 16   /* pinned: caster_ai.c (auto-placed, 3.7 KB) shares it */
// Briar Crown's body (#1726): eat and grow, the wall, the bursts. The coil,
// the snag mark and the cue cells are briar_coil.c's. See briar_snake.h.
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

u8 br_food_x, br_food_y;
u8 br_grow, br_gulp, br_wall, br_burst_t, br_stretch;
u8 br_snag_seg, br_snag_x, br_snag_y, br_lit_end;
static u8 pending;                    // grown once the bulge reaches the tip
static u8 clock, cut_t, burst_cd, lag, relax_t;
static u8 bump_t, spend_due;

// The opening's four meals (enemy_serpent.c's route) and the unwind's.
static const u8 open_x[4] = { 60, 76, 92, 36 };
static const u8 open_y[4] = { 88, 76, 68, 100 };
static const u8 turn_x[4] = { 36, 180, 180, 36 };
static const u8 turn_y[4] = { 28, 28, 100, 100 };

void briar_snake_reset(void) BANKED {
    br_food_x = br_food_y = br_grow = br_gulp = br_wall = br_burst_t = br_stretch = 0;
    br_snag_seg = br_snag_x = br_snag_y = br_lit_end = br_cue_n = 0;
    pending = clock = cut_t = lag = relax_t = bump_t = spend_due = 0;
    burst_cd = 120;
    briar_snag_unmark();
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

// ------------------------------------------------------------ the throw

// Off the hedge (#1751), by the Bane Brute's shove: sideways from a straight
// run, to the side the hero is on, and out from the outside of a corner. Rock
// in the way: through to the other side.
void bane_brute_apply_knockback(i8 kx, i8 ky) BANKED;    // enemy_new_ai.c

// The neighbours' offsets cancel on a straight run and point into a corner.
static i8 away(const u8 *p) {
    i8 d = (i8)((u8)(p[-1] - p[0]) + (u8)(p[1] - p[0]));
    return d > 3 ? -1 : d < -3 ? 1 : 0;
}

void briar_fling(u8 seg) BANKED {
    const u8 *x, *y;
    u8 px = (u8)player.x, py = (u8)player.y;
    i8 fx, fy;
    // The tip has no segment behind it: it lies as the one before it does.
    if (seg >= SERPENT_TAIL_MAX) seg = SERPENT_TAIL_MAX - 1;
    x = serpent_tail_x + seg;
    y = serpent_tail_y + seg;
    fx = away(x);
    fy = away(y);
    if (!(fx | fy)) {
        if (x[-1] == *x) fx = (u8)(px + 8) < *x ? -1 : 1;
        else fy = (u8)(py + 12) < *y ? -1 : 1;
    }
    bane_brute_apply_knockback(fx, fy);
    // Hardly moved on either axis (rock, or a corner of the arena): out the
    // other way.
    if ((u8)((u8)player.x - px + 7) < 15 && (u8)((u8)player.y - py + 7) < 15)
        bane_brute_apply_knockback((i8)-fx, (i8)-fy);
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

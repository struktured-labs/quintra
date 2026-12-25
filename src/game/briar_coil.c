#pragma bank 9   /* pinned: beside enemy_serpent.c, and 9 has room */
// Briar Crown's coil round the hero, the mark on the hedge a lunge will hit,
// and the list of hedge cells that show a special tile (#1726). Split from
// briar_snake.c so both fit the 64 banks. See briar_snake.h.
#include <gb/gb.h>
#include "core/types.h"
#include "game/boss_phase.h"
#include "game/briar_crown.h"
#include "game/briar_snake.h"
#include "game/enemy_ai.h"
#include "game/entity.h"
#include "game/player.h"
#include "game/projectile.h"
#include "game/room.h"
#include "game/run_state.h"
#include "render/tiles.h"

#define COIL_TICKS 120      // the constrict: most of a ring round the hero

u8 br_cue_n, br_cue_x[BR_CUES], br_cue_y[BR_CUES], br_cue_tile[BR_CUES];
static u8 coil_x0, coil_x1, coil_y0, coil_y1, coil_leg, coil_far;
static u8 scan;                       // the lane scan: px / 6, 0xFF done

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

// ------------------------------------------------------------ winded

// Winded (#1726): seconds shut before an attack tires it, the tell, the open.
#ifndef WIND_GAP
#define WIND_GAP     12
#endif
#define WIND_TELL    30
#ifndef WIND_OPEN
#define WIND_OPEN    90
#endif

// Shut for long enough, an attack leaves it winded: it stops where it is,
// panting (the snag's state: no wall, no darts), then hangs open. Asked as an
// attack ends, not on a clock of its own: this arena has no tick to spare.
u8 briar_wind(entity_t *e) BANKED {
    if ((u8)((u8)run_state.run_timer - br_shut_at) < WIND_GAP) return 0;
    br_wind = RUN_IS_EASY() ? WIND_OPEN + WIND_OPEN / 2 : WIND_OPEN;
    br_lunge_t = (u8)(br_wind + WIND_TELL);
    e->vx = e->vy = 0;
    e->ai_data[7] = WIND_TELL;
    briar_sound(BRS_WINDED);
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

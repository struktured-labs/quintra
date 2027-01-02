#pragma bank 44   // beside trap_magma.c, whose helpers it shares (trap_floor.h)
// Thorn blooms (#1383): a solid 2x2 seed pod that, on a beat, pulses as a
// warning and then grows a band of thorns outward a step at a time
// (Chebyshev radius 1, 2, 3 round the pod), holds it, and draws it back in
// (2, 1) before resting again. A room with no 8x8 open square gets a
// bloom of reach 2 (6x6): its band stops at radius 2.
//
//   . . . . . . . .      radius 3 (shown one ring thick for clarity): the
//   . t t t t t t .      square three tiles out from the pod, less a gap
//   . t . . . . t .      in line with the pod on one side (here north).
//   . t . P P . t .      Each step takes one ring away and adds one, so
//   . t . P P . t .      the band keeps its thickness as it moves, the
//   . t . . . . t .      floor behind it is clear, and the gap, the same
//   . t t t t t t .      cells in every ring, is a straight lane through.
//   . . . . . . . .
//
// The gap opens on the side away from the hero, chosen as each pulse
// starts. The stage sets the tier (#2101; no room before Verdant Hollow
// has floor traps): Verdant's band is two rings thick with a 2-tile gap.
// From the Ember Depths the gap is one tile; from the Shadow Keep the band
// is three rings (the whole reach at the hold). Each tier also rests and
// pulses less and steps out faster.
//
// Fair first: the pod pulses (its art flips between the shut bud and the
// glowing open bloom every 8 passes, with a tick) before any thorn shows,
// THORN_PULSE_PASSES for a room's first bloom, 28 to 56 after it by tier.
// A thorn under the hero's feet costs a heart; the pod and the pulse never
// do. Thorns are floor to everyone (they borrow a walkable Riftwild id), so
// a band hurts but never walls the hero or a monster in, and it never comes
// near a door or the arrival point (the sweep rules in trap_wheel.c).
//
// BG only, no OBJ. A step erases one ring and paints one, each at most 26
// cells, split into jobs of one pass each (rows, then sides: 16 cells at
// most). A job's writes run past one VBlank (GBDK waits on STAT per cell),
// so they cost that pass a few scanlines; the timer pauses while a job is
// in hand. The pod and thorn art live at bank-1 tiles BGT_THORN_POD and
// BGT_THORN (tiles.h), re-uploaded at each step, which heals anything that
// overwrote them.

#include <gb/gb.h>
#include <gb/cgb.h>

#include "audio/sfx.h"
#include "core/types.h"
#include "game/player.h"
#include "game/run_state.h"
#include "game/trap_hazards.h"
#include "game/trap_magma.h"
#include "game/trap_floor.h"
#include "render/tiles.h"

#include "game/trap_thorn_art.h"

#define TS THORN_S

// Stage tiers (#2101): 0 Verdant Hollow (stage index 1), 1 the Ember
// Depths to the Toxic Mire, 2 the Shadow Keep on, the post-win descent
// included. Each tier rests less, pulses less after the room's first bloom
// (the first always pulses THORN_PULSE_PASSES), steps out faster and draws
// a thicker band; from tier 1 the gap is one tile wide. Before #2101 every
// bloom rested 96, pulsed 56 and stepped out every 20 passes, one ring
// thick, with a 2-tile gap that turned a quarter every bloom.
#define THORN_TIERS 3
static const u8 tier_rest[THORN_TIERS]  = { 80, 64, 56 };
static const u8 tier_pulse[THORN_TIERS] = { 40, 32, 28 };
static const u8 tier_grow[THORN_TIERS]  = { 16, 14, 12 };
static const u8 tier_thick[THORN_TIERS] = { 2, 2, 3 };

// Passes per step of the beat (the hold and the way back in; the rest, the
// pulse and the way out come from the tier), and the band's outer radius.
static const u8 step_passes[THORN_STEPS] = { 0, 0, 0, 0, 44, 16, 16 };
static const u8 step_radius[THORN_STEPS] = { 0, 0, 1, 2, 3, 2, 1 };

static u8 passes(u8 step) {
    u8 t = TS->tier;
    if (step == THORN_REST) return tier_rest[t];
    if (step == THORN_PULSE) return TS->late ? tier_pulse[t] : THORN_PULSE_PASSES;
    if (step < 4) return tier_grow[t];
    return step_passes[step];
}

static void pod_art(const u8 *art) {
    VBK_REG = 1;
    set_bkg_data(BGT_THORN_POD, 1, art);
    VBK_REG = 0;
}

static void thorn_upload(void) {
    VBK_REG = 1;
    set_bkg_data(BGT_THORN, 1, thorn_art);
    VBK_REG = 0;
}

// The ring cell (x, y) at radius d is in the gap: the two cells in line
// with the pod, or from tier 1 the first of them. Every ring of a band
// leaves the same cells, so the gap is one straight lane to the pod.
static u8 in_gap(u8 x, u8 y, u8 d) {
    u8 w = TS->tier ? 1 : 2;
    switch (TS->gap) {
    case 0: return y == (u8)(TS->py - d) && (u8)(x - TS->px) < w;
    case 1: return x == (u8)(TS->px + 1 + d) && (u8)(y - TS->py) < w;
    case 2: return y == (u8)(TS->py + 1 + d) && (u8)(x - TS->px) < w;
    default: return x == (u8)(TS->px - d) && (u8)(y - TS->py) < w;
    }
}

// The band at outer radius d is rings d-thick+1 .. d (those of at least 1).
// A step from TS->radius to TS->want (one apart) takes one ring away and
// adds one: these give their radii, 0 for none.
static u8 band_erase(void) {
    u8 t = tier_thick[TS->tier];
    if (TS->want > TS->radius) return TS->want > t ? (u8)(TS->want - t) : 0;
    return TS->radius;
}

static u8 band_paint(void) {
    u8 t = tier_thick[TS->tier];
    if (TS->want > TS->radius) return TS->want;
    return TS->want >= t ? (u8)(TS->want - t + 1) : 0;
}

// A bloom's gap faces away from the hero as its pulse starts, on the axis
// the hero is further out along. The band is gone by then (the rest is
// longer than any repaint), so no drawn ring is left with another gap.
static void aim_gap(void) {
    i16 dx = (i16)(((player.x + 8) >> 3) << 1) - (i16)((TS->px << 1) + 1);
    i16 dy = (i16)(((player.y + 12) >> 3) << 1) - (i16)((TS->py << 1) + 1);
    i16 ax = dx < 0 ? -dx : dx, ay = dy < 0 ? -dy : dy;
    if (ax >= ay) TS->gap = dx > 0 ? 3 : 1;
    else TS->gap = dy > 0 ? 0 : 2;
}

static void cell(u8 x, u8 y, u8 d, u8 tile, u8 attr) {
    if (in_gap(x, y, d)) return;
    tf_set_raw(x, y, tile);
    tf_draw_cell(x, y, tile, attr);
}

// Half of the ring at radius d: its top and bottom rows (sides = 0), or
// its left and right columns between them (sides = 1).
static void ring_part(u8 d, u8 sides, u8 tile, u8 attr) {
    u8 x0 = (u8)(TS->px - d), x1 = (u8)(TS->px + 1 + d);
    u8 y0 = (u8)(TS->py - d), y1 = (u8)(TS->py + 1 + d), i;
    if (!sides) {
        for (i = x0; i <= x1; ++i) {
            cell(i, y0, d, tile, attr);
            cell(i, y1, d, tile, attr);
        }
    } else {
        for (i = (u8)(y0 + 1); i < y1; ++i) {
            cell(x0, i, d, tile, attr);
            cell(x1, i, d, tile, attr);
        }
    }
}

// One repaint job: erase the ring the step takes away (rows, sides), then
// draw the one it adds (rows, sides). The cells change in the backing store
// in the same pass as on screen, so the hurt test never sees a ghost.
static void run_job(void) {
    wait_vbl_done();
    switch (TS->job) {
    case THORN_JOB_ERASE_ROWS:
        ring_part(band_erase(), 0, BGT_FLOOR, BGPAL_FLOOR);
        TS->job = THORN_JOB_ERASE_COLS;
        return;
    case THORN_JOB_ERASE_COLS:
        ring_part(band_erase(), 1, BGT_FLOOR, BGPAL_FLOOR);
        if (band_paint()) {
            TS->job = THORN_JOB_PAINT_ROWS;
            return;
        }
        break;
    case THORN_JOB_PAINT_ROWS:
        thorn_upload();
        ring_part(band_paint(), 0, BGT_THORN, BGA_THORN);
        TS->job = THORN_JOB_PAINT_COLS;
        return;
    default:
        ring_part(band_paint(), 1, BGT_THORN, BGA_THORN);
        break;
    }
    TS->radius = TS->want;
    TS->job = THORN_JOB_NONE;
}

// trap_magma_prepare calls this in a dungeon room the trap rules allowed:
// first in Verdant Hollow and Toxic Mire (themes 1 and 4), last elsewhere,
// and never in the Frost Vault, post-win descent included (theme 3).
void trap_thorn_prepare(u8 theme) BANKED {
    u8 r = trap_seed(TRAP_SALT_THORN_ROLL), s, reach, hx, hy;
    u8 stage = run_state.bosses_beaten;
    if (theme == 3) return;
    // Half of the home dungeons' rooms roll a pod, two in seven elsewhere;
    // then the sweep needs a big open square (about half the big rooms).
    // trap_hash's low bits ignore the stage, so the rolls take a modulo by
    // a number that is not a power of two (r % 8 would be r & 7: the same
    // rooms in every dungeon).
    if (theme == 1 || theme == 4) {
        if ((u8)(r % 6) >= 3) return;
    } else if ((u8)(r % 7) >= 2) {
        return;
    }
    // The full reach is an 8x8 square; Verdant's groves and the Mire's
    // pools seldom leave one, so a bloom there reaches two rings (6x6).
    s = trap_seed(TRAP_SALT_THORN_PLACE);
    reach = 3;
    if (!tf_find_sweep(s, 3, &hx, &hy)) {
        reach = 2;
        if (!tf_find_sweep(s, 2, &hx, &hy)) return;
    }
    tf_clear_sweep(hx, hy, reach, BGT_THORN_POD);
    TS->reach = reach;
    TS->px = hx;
    TS->py = hy;
    TS->step = THORN_REST;
    // A short first rest, so the hero sees a bloom soon after arriving
    // (from at least four tiles off: the sweep keeps the hero clear).
    TS->timer = 48;
    TS->radius = 0;
    TS->gap = 0;   // aimed at the first pulse
    TS->job = THORN_JOB_NONE;
    TS->want = 0;
    // The post-win descent (bosses_beaten 9 on) is the last tier.
    TS->tier = (u8)(stage < 2 ? 0 : stage < 5 ? 1 : 2);
    TS->late = 0;
    magma_count = THORN_MARK;
    pod_art(thorn_bud_art);
    thorn_upload();
}

u8 trap_thorn_tick(u8 feet_tile) BANKED {
    if (TS->job) {
        run_job();
    } else if (TS->timer > 1) {
        --TS->timer;
        // The pulse: bud and bloom trade places every 8 passes.
        if (TS->step == THORN_PULSE && !(TS->timer & 7)) {
            wait_vbl_done();
            pod_art((TS->timer & 8) ? thorn_bloom_art : thorn_bud_art);
        }
    } else {
        u8 next = (u8)(TS->step + 1);
        if (next == THORN_STEPS) next = THORN_REST;
        TS->step = next;
        TS->timer = passes(next);
        wait_vbl_done();
        if (next == THORN_PULSE) {
            TS->late = 1;
            aim_gap();
            sfx_play(SFX_TICK);
            pod_art(thorn_bloom_art);
        } else if (next == THORN_REST) {
            pod_art(thorn_bud_art);
        }
        TS->want = step_radius[next];
        if (TS->want > TS->reach) TS->want = TS->reach;
        if (TS->want != TS->radius)
            TS->job = band_erase() ? THORN_JOB_ERASE_ROWS : THORN_JOB_PAINT_ROWS;
    }
    if (feet_tile == BGT_THORN && !player.iframes) return tf_hurt(2, 50);
    return 0;
}

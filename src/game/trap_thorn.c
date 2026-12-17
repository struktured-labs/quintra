#pragma bank 44   // beside trap_magma.c, whose helpers it shares (trap_floor.h)
// Thorn blooms (#1383): a solid 2x2 seed pod that, on a beat, pulses as a
// warning and then grows ONE ring of thorns outward a step at a time
// (Chebyshev radius 1, 2, 3 round the pod), holds it, and draws it back in
// (2, 1) before resting again. A room with no 8x8 open square gets a
// bloom of reach 2 (6x6): its ring stops at radius 2.
//
//   . . . . . . . .      radius 3 (shown): the ring is the square band
//   . t t t t t t .      three tiles out from the pod, less a 2-tile gap
//   . t . . . . t .      on one side (here north). The gap turns a quarter
//   . t . P P . t .      with every bloom. Each step erases the old ring
//   . t . P P . t .      before the new one is drawn, so there is only ever
//   . t . . . . t .      one band of thorns, the floor behind it is clear,
//   . t t t t t t .      and the gap leaves a way through.
//   . . . . . . . .
//
// Fair first: the pod pulses for THORN_PULSE_PASSES (its art flips between
// the shut bud and the glowing open bloom every 8 passes, with a tick)
// before any thorn shows. A thorn under the hero's feet costs a heart.
// Thorns are floor to everyone (they borrow a walkable Riftwild id), so a
// ring hurts but never walls the hero or a monster in, and it never comes
// near a door or the arrival point (the sweep rules in trap_wheel.c).
//
// BG only, no OBJ. A ring step repaints at most 26 cells, split into jobs
// of one pass each (rows, then sides: 16 cells at most). A job's writes
// run past one VBlank (GBDK waits on STAT per cell), so they cost that
// pass a few scanlines; the timer pauses while a job is in hand. The pod and thorn art live at bank-1
// tiles BGT_THORN_POD and BGT_THORN (tiles.h), re-uploaded at each step,
// which heals anything that overwrote them.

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

// Passes per step of the beat, and the ring's radius in each.
static const u8 step_passes[THORN_STEPS] = { 96, THORN_PULSE_PASSES, 20, 20, 44, 16, 16 };
static const u8 step_radius[THORN_STEPS] = { 0, 0, 1, 2, 3, 2, 1 };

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

// The ring cell (x, y) at radius d is in the gap.
static u8 in_gap(u8 x, u8 y, u8 d) {
    switch (TS->gap) {
    case 0: return y == (u8)(TS->py - d) && (u8)(x - TS->px) < 2;
    case 1: return x == (u8)(TS->px + 1 + d) && (u8)(y - TS->py) < 2;
    case 2: return y == (u8)(TS->py + 1 + d) && (u8)(x - TS->px) < 2;
    default: return x == (u8)(TS->px - d) && (u8)(y - TS->py) < 2;
    }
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

// One repaint job: erase the drawn ring (rows, sides), then draw the one at
// TS->want (rows, sides). The ring's cells change in the backing store in
// the same pass as on screen, so the hurt test never sees a ghost.
static void run_job(void) {
    wait_vbl_done();
    switch (TS->job) {
    case THORN_JOB_ERASE_ROWS:
        ring_part(TS->radius, 0, BGT_FLOOR, BGPAL_FLOOR);
        TS->job = THORN_JOB_ERASE_COLS;
        return;
    case THORN_JOB_ERASE_COLS:
        ring_part(TS->radius, 1, BGT_FLOOR, BGPAL_FLOOR);
        TS->radius = 0;
        if (TS->want) {
            TS->job = THORN_JOB_PAINT_ROWS;
        } else {
            // The ring is gone: only now may the gap turn (the erase skips
            // the gap's cells, so it must match the gap the ring was drawn
            // with).
            TS->gap = (u8)((TS->gap + 1) & 3);
            TS->job = THORN_JOB_NONE;
        }
        return;
    case THORN_JOB_PAINT_ROWS:
        thorn_upload();
        ring_part(TS->want, 0, BGT_THORN, BGA_THORN);
        TS->job = THORN_JOB_PAINT_COLS;
        return;
    default:
        ring_part(TS->want, 1, BGT_THORN, BGA_THORN);
        TS->radius = TS->want;
        TS->job = THORN_JOB_NONE;
        return;
    }
}

// trap_magma_prepare calls this in a dungeon room the trap rules allowed:
// first in Verdant Hollow and Toxic Mire (themes 1 and 4), last elsewhere,
// and never in the Frost Vault, post-win descent included (theme 3).
void trap_thorn_prepare(u8 theme) BANKED {
    u8 r = trap_seed(TRAP_SALT_THORN_ROLL), s, reach, hx, hy;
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
    // r % 4 would be r & 3, the same side in every dungeon.
    TS->gap = (u8)((u8)(r % 9) & 3);
    TS->job = THORN_JOB_NONE;
    TS->want = 0;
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
        TS->timer = step_passes[next];
        wait_vbl_done();
        if (next == THORN_PULSE) {
            sfx_play(SFX_TICK);
            pod_art(thorn_bloom_art);
        } else if (next == THORN_REST) {
            pod_art(thorn_bud_art);
        }
        TS->want = step_radius[next];
        if (TS->want > TS->reach) TS->want = TS->reach;
        if (TS->want != TS->radius)
            TS->job = TS->radius ? THORN_JOB_ERASE_ROWS : THORN_JOB_PAINT_ROWS;
    }
    if (feet_tile == BGT_THORN && !player.iframes) return tf_hurt(2, 50);
    return 0;
}

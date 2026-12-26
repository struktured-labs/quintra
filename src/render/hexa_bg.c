#pragma bank 46
// Hexa Dragmar's 31x31 sanctum (#1300 step 4): the whole beast is the
// background. The art (hexa_sanctum_art.c, generated, in this bank) is
// painted once on entry and on every resume. After that a frame only
// rewrites the few cells a limb's pose or a coil hazard changes, inside a
// per-frame cell budget; tile data never changes mid-fight.
//
// Collision: room_tilemap holds BGT_FLOOR for every cell (the hero walks
// over the coils, and room_player_position_in_bounds keeps it in the
// world); the real tile ids live only in VRAM. A room_tilemap id is also a
// collision id, so art ids never go there (epic spec, section 2).

#include <gb/gb.h>
#include <gb/cgb.h>
#include <stddef.h>

#include "core/types.h"
#include "game/room.h"
#include "game/spawn_reach.h"
#include "render/hexa_bg.h"
#include "render/hexa_sanctum_art.h"
#include "render/palette.h"
#include "game/boss_flash.h"
#include "game/hexa_boss.h"
#include "game/hexa_fall.h"
#include "game/hexa_heads.h"
#include "render/tiles.h"

// Fight state in the spawn-reach scratch, bytes 646..666 (SCRATCH_GOLEM):
// the huge Golem's and Hydra's, whose fights are never in this room, and the
// room traps', which a boss room never has (spawn_reach.h). A brood spawn's
// flood stays below byte 608, the arena's cues hold 608..613, and the Doom
// Strike has 614..640 (#1586: this state sat on those bytes before).
typedef struct {
    u8 pose_have[HEXA_BG_LIMBS];   // pose on screen per limb (0 idle, 1)
    u8 pose_want[HEXA_BG_LIMBS];
    u8 pose_i;                     // cell cursor in the list being written.
                                   // Byte 658 is the Golem's statue flag,
                                   // which a room redraw clears: the stamp
                                   // after it starts every swap over
    u8 pose_limb;                  // limb being rewritten, 0xFF none
    u8 coil_state;                 // HEXA_COIL_*
    u8 coil_seg[HEXA_COIL_MAX];    // the lit wave's segments, 0 unused
    u8 coil_slot;                  // segment slot being painted; MAX: done
    u8 coil_run;                   // run cursor in that segment
} hexa_bg_state_t;
static u8 pose_from;           // its old pose (those cells go back to idle)
static u8 pose_to;
static u8 flash;               // the warning flash's frame count

#define ST ((hexa_bg_state_t *)((u8 *)reach_queue + HEXA_BG_SCRATCH_OFS))

// #1300 step 5: a floor mark, the area attacks' other shape (a slam's
// square, the tail's band with its safe lane). It shares the coil wave's
// state (s->coil_state) and palette 4: one area attack at a time.
// Columns gap0..gap1 of the box are left unmarked (gap0 > gap1: none).
static u8 mark_on;
static u8 mark_x0, mark_y0, mark_x1, mark_y1, mark_gap0, mark_gap1;
static u8 mark_row;           // row being painted; past mark_y1: done
static u8 mark_col;
typedef char hexa_bg_fits[(HEXA_BG_SCRATCH_OFS + sizeof(hexa_bg_state_t) <= 667) ? 1 : -1];
// HEXA_BG_POSE_HAVE / HEXA_BG_POSE_LIMB (hexa_bg.h) read these two fields.
typedef char hexa_bg_pose_have_at_0[(offsetof(hexa_bg_state_t, pose_have) == 0) ? 1 : -1];
typedef char hexa_bg_statue_byte[(offsetof(hexa_bg_state_t, pose_i) == 658 - HEXA_BG_SCRATCH_OFS) ? 1 : -1];
typedef char hexa_bg_pose_limb_at[(offsetof(hexa_bg_state_t, pose_limb) == 2 * HEXA_BG_LIMBS + 1) ? 1 : -1];

// Cells a frame may rewrite (a map byte and an attribute each, or one
// attribute for a coil). A pose list is at most ~55 cells and a segment
// ~57, so a swap lands in 2-4 frames.
#define CELL_BUDGET 20

static const u16 floor_bg[4] = {
    BGR555(18, 16, 22), BGR555(13, 11, 17), BGR555(8, 6, 12), BGR555(4, 3, 7)
};
static const u16 shot_warm[4] = {
    BGR555(0, 0, 0), BGR555(2, 1, 4), BGR555(31, 14, 22), BGR555(31, 31, 29)
};
static const u16 shot_cool[4] = {
    BGR555(0, 0, 0), BGR555(2, 1, 4), BGR555(10, 29, 31), BGR555(31, 31, 29)
};

// hexa31_palettes order: BG 1, 2, 3, 4 (the hot coil), 5 (body), 6 (heart).
#define PAL_HOT   (&hexa31_palettes[12])
#define PAL_BODY  (&hexa31_palettes[16])
#define PAL_HEART (&hexa31_palettes[20])

static u8 *map_addr(u8 x, u8 y) {
    return (u8 *)(0x9800u + ((u16)ROOM_BG_MAP_Y(y) << 5) + ROOM_BG_MAP_X(x));
}

static u8 in_mark(u8 x, u8 y) {
    if (!mark_on || x < mark_x0 || x > mark_x1 || y < mark_y0 || y > mark_y1) return 0;
    return (x < mark_gap0 || x > mark_gap1) ? 1 : 0;
}

// Palette 4 for a marked cell. The calm leaves heads and heart alone.
static u8 tint(u8 a) {
    if (ST->coil_state == HEXA_COIL_CALM && (a & 7) != 5) return a;
    return (u8)((a & 0x68) | 4);
}

// The attribute the art has in a cell: a broken head's own (#1818), or the
// idle sanctum's.
static u8 art_attr(u16 idx, u8 x, u8 y) {
    u8 a;
    if (hexa_heads_out && (a = hexa_fall_attr(x, y)) != 0xFF) return a;
    return hexa31_attr[idx];
}

// The attribute a cell should show now: its art's, the lit coil's, or a
// floor mark's (palette 4, never over the sprites: the hero must see its
// own feet in a slam).
static u8 live_attr(u16 idx, u8 x, u8 y) {
    hexa_bg_state_t *s = ST;
    u8 a = art_attr(idx, x, y);
    u8 seg = hexa31_seg[idx];
    u8 k;
    if (s->coil_state == HEXA_COIL_OFF) return a;
    if (mark_on && in_mark(x, y))
        return tint(a);
    if (!seg) return a;
    for (k = 0; k < HEXA_COIL_MAX; ++k) {
        if (s->coil_seg[k] != seg) continue;
        a = (u8)((a & 0x68) | 4);
        if (s->coil_state == HEXA_COIL_HOT) a |= 0x80;
        break;
    }
    return a;
}

static void put_cell(u8 x, u8 y, u8 tile, u8 attr) {
    u8 *p = map_addr(x, y);
    VBK_REG = 0;
    set_vram_byte(p, tile);
    VBK_REG = 1;
    set_vram_byte(p, attr);
    VBK_REG = 0;
}

static void load_tiles(void) {
    const u8 *src = hexa31_tiles_b0;
    const u8 *run = hexa31_b0_runs;
    VBK_REG = 1;
    set_bkg_data(0, HEXA31_TILES_B1, hexa31_tiles_b1);
    VBK_REG = 0;
    while (run[1]) {
        set_bkg_data(run[0], run[1], src);
        src += (u16)run[1] << 4;
        run += 2;
    }
}

// The sanctum owns BG slots 0..6 while it is up (palette.h palette_bg_lock):
// its own loads lift the lock around the write.
#define HEXA_PAL_LOCK 0x7F

static void own_load(u8 slot, const u16 *colors) {
    u8 lock = palette_bg_lock;
    palette_bg_lock = 0;
    palette_bg_load(slot, colors);
    palette_bg_lock = lock;
}

// The warning flash rewrites slot 4 every 4 frames. palette_bg_load would
// arm the VBlank heal each time, and on a busy frame the heal waits a whole
// VBlank: a flash that costs a frame. The flash is cosmetic, and the state
// changes (hexa_bg_coil_hot/_end) still go through own_load and its heal,
// so this writes one colour at the start of each of four HBlanks (or now,
// in VBlank or with the LCD off) and keeps the shadow true for the veil.
static void flash_load(const u16 *colors) {
    const u8 *src = (const u8 *)colors;
    u8 *shadow = (u8 *)palette_bg_shadow[4];
    u8 c, lo, hi;
    for (c = 0; c < 8; ++c) shadow[c] = src[c];
    if (palette_veil) return;
    for (c = 0; c < 8; c += 2) {
        u8 done = 0;
        lo = src[c];
        hi = src[c + 1];
        while (!done) {
            if ((LCDC_REG & LCDCF_ON) && LY_REG < 144u) {
                // STAT mode bits: wait for mode 3, then for mode 0 to begin.
                // From the last lines this waits out VBlank, about 10 lines.
                while ((STAT_REG & 3u) != 3u) ;
                while (STAT_REG & 3u) ;
            }
            // #1300 step 4: an interrupt between the two data writes pushed
            // the high byte into mode 3, which ignores it: one colour showed
            // the hot low byte over the body's high byte (0x2CD1) until the
            // next flash, 4 frames. Write index and both bytes with
            // interrupts off, and only in mode 0 or 1: mode 2's 80 dots
            // always follow, so the three writes never reach mode 3. Mode 2
            // itself could end mid-write, so it retries like a missed HBlank.
            CRITICAL {
                if (!(LCDC_REG & LCDCF_ON) || !(STAT_REG & 2u)) {
                    rBCPS = (u8)(0x80 | (4u << 3) | c);
                    rBCPD = lo;
                    rBCPD = hi;
                    done = 1;
                }
            }
        }
    }
}

// Channel by channel, halfway between two colours.
static u16 mix(u16 a, u16 b) {
    return (u16)(((a & 0x7BDE) >> 1) + ((b & 0x7BDE) >> 1));
}

// #1765: a shut heart is the body's own stone, so nothing glows that cannot
// be hurt. Each phase cleared gives back some of its colour, and the open
// heart has all of it.
static void heart_colors(u8 phase, u8 dim) {
    u16 c[4];
    u8 i;
    c[0] = PAL_HEART[0];             // the floor's navy, in every slot
    for (i = 1; i < 4; ++i) {
        u16 v = PAL_HEART[i];
        if (!hexa_heart_open) {
            // A quarter, then half: never close to the open heart's own.
            v = phase ? mix(PAL_BODY[i], v) : PAL_BODY[i];
            if (phase == 1) v = mix(PAL_BODY[i], v);
        }
        if (dim) v = (u16)((v >> 1) & 0x3DEF);
        c[i] = v;
    }
    own_load(6, c);
}

void hexa_bg_heart_lit(u8 lit) BANKED {
    u16 c[4];
    u8 i;
    if (boss_flash_t) return;      // a hit's white has the heart (#1738)
    for (i = 0; i < 4; ++i) c[i] = PAL_HEART[i];
    if (lit == 2) { c[2] = c[3]; c[3] = 0x7FFF; }
    own_load(6, c);
}

static void load_colors(u8 phase) {
    u8 p;
    own_load(0, floor_bg);           // the HUD window's lane, as before
    for (p = 0; p < 3; ++p) own_load((u8)(p + 1), &hexa31_palettes[p * 4]);
    own_load(4, ST->coil_state == HEXA_COIL_HOT ? PAL_HOT : PAL_BODY);
    own_load(5, PAL_BODY);
    heart_colors(phase, 0);
    palette_obj_load(3, shot_warm);
    palette_obj_load(4, shot_cool);
}

void hexa_bg_prepare(void) BANKED {
    hexa_bg_state_t *s = ST;
    u8 x, y;
    for (y = 0; y < ROOM_H; ++y)
        for (x = 0; x < ROOM_W; ++x) room_tilemap[y][x] = BGT_FLOOR;
    for (y = 0; y < ROOM_H; ++y)
        for (x = 0; x < ROOM_WIDE_EXT_TILES; ++x) room_world_extension[y][x] = BGT_FLOOR;
    for (y = 0; y < ROOM_WIDE_BOTTOM_ROWS; ++y)
        for (x = 0; x < ROOM_WIDE_W_TILES; ++x) room_world_bottom[y][x] = BGT_FLOOR;
    for (x = 0; x < HEXA_BG_LIMBS; ++x) s->pose_have[x] = s->pose_want[x] = 0;
    for (x = 0; x < HEXA_COIL_MAX; ++x) s->coil_seg[x] = 0;
    s->pose_limb = 0xFF;
    s->coil_state = HEXA_COIL_OFF;
    s->coil_slot = HEXA_COIL_MAX;
    s->coil_run = 0;
    flash = 0;
    mark_on = 0;
    mark_row = 0xFF;
}

void hexa_bg_paint(void) BANKED {
    u8 y;
    for (y = 0; y < HEXA31_N; ++y) {
        VBK_REG = 0;
        set_bkg_tiles(ROOM_BG_MAP_X(0), ROOM_BG_MAP_Y(y), HEXA31_N, 1,
                      &hexa31_map[(u16)y * HEXA31_N]);
        VBK_REG = 1;
        set_bkg_tiles(ROOM_BG_MAP_X(0), ROOM_BG_MAP_Y(y), HEXA31_N, 1,
                      &hexa31_attr[(u16)y * HEXA31_N]);
    }
    VBK_REG = 0;
}

void hexa_bg_stamp(u8 spotlight, u8 phase) BANKED {
    hexa_bg_state_t *s = ST;
    u8 i;
    (void)spotlight;
    // room_draw_tilemap has just drawn the all-floor collision proxies (and
    // a Colossus arena's far chamber): the art goes over all of it. Bank 6
    // has no room for a sanctum branch there, so it costs a second paint on
    // entry and resume only.
    hexa_bg_paint();
    load_tiles();
    load_colors(phase);
    palette_bg_lock = HEXA_PAL_LOCK;
    // Every cell is idle art now: the tick lays the live poses and the lit
    // wave down again. A hot wave stops hurting until it is drawn again
    // (hexa_bg_coil_hits).
    for (i = 0; i < HEXA_BG_LIMBS; ++i) s->pose_have[i] = 0;
    s->pose_limb = 0xFF;
    if (s->coil_state != HEXA_COIL_OFF) {
        s->coil_slot = 0;
        s->coil_run = 0;
        mark_row = mark_on ? mark_y0 : 0xFF;
        mark_col = mark_x0;
    }
}

void hexa_bg_set_phase(u8 phase, u8 spotlight) BANKED {
    (void)spotlight;
    heart_colors(phase, 0);
}

void hexa_bg_core_blink(u8 dim) BANKED {
    if (boss_flash_t) return;      // a hit's white has the heart (#1738)
    heart_colors(2, dim);
}

void hexa_bg_pose(u8 limb, u8 pose) BANKED {
    if (limb < HEXA_BG_LIMBS && pose <= HEXA_POSE_ATTACK) ST->pose_want[limb] = pose;
}

static void coil_repaint(u8 state) {
    hexa_bg_state_t *s = ST;
    s->coil_state = state;
    s->coil_slot = 0;
    s->coil_run = 0;
    mark_row = mark_on ? mark_y0 : 0xFF;
    mark_col = mark_x0;
}

void hexa_bg_coil_start(const u8 *segs) BANKED {
    hexa_bg_state_t *s = ST;
    u8 k;
    mark_on = 0;
    for (k = 0; k < HEXA_COIL_MAX; ++k)
        s->coil_seg[k] = (segs[k] <= HEXA31_SEGS) ? segs[k] : 0;
    flash = 0;
    own_load(4, PAL_BODY);
    coil_repaint(HEXA_COIL_WARN);
}

void hexa_bg_mark_start(u8 x0, u8 y0, u8 x1, u8 y1, u8 gap0, u8 gap1) BANKED {
    hexa_bg_state_t *s = ST;
    u8 k;
    for (k = 0; k < HEXA_COIL_MAX; ++k) s->coil_seg[k] = 0;
    if (x1 >= HEXA31_N) x1 = HEXA31_N - 1;
    if (y1 >= HEXA31_N) y1 = HEXA31_N - 1;
    mark_x0 = x0; mark_y0 = y0; mark_x1 = x1; mark_y1 = y1;
    mark_gap0 = gap0; mark_gap1 = gap1;
    mark_on = 1;
    flash = 0;
    own_load(4, PAL_BODY);
    coil_repaint(HEXA_COIL_WARN);
}

void hexa_bg_calm(u8 x0, u8 y0, u8 x1, u8 y1) BANKED {
    hexa_bg_mark_start(x0, y0, x1, y1, 0xFF, 0);
    ST->coil_state = HEXA_COIL_CALM;
}

u8 hexa_bg_mark_hits(u8 tx, u8 ty) BANKED {
    if (ST->coil_state != HEXA_COIL_HOT || ST->coil_slot < HEXA_COIL_MAX
        || mark_row != 0xFF) return 0;
    return in_mark(tx, ty);
}

void hexa_bg_coil_hot(void) BANKED {
    if (ST->coil_state == HEXA_COIL_OFF) return;
    own_load(4, PAL_HOT);
    // A floor mark's cells already show palette 4 (no BG priority to add,
    // unlike a coil): only the colours turn hot, so nothing is repainted
    // and it burns from this frame, once its warning was fully drawn.
    if (mark_on) {
        ST->coil_state = HEXA_COIL_HOT;
        return;
    }
    coil_repaint(HEXA_COIL_HOT);
}

void hexa_bg_coil_end(void) BANKED {
    if (ST->coil_state == HEXA_COIL_OFF) return;
    // The painter puts the art's attributes back (live_attr keys on the
    // state, now off); the segments are dropped once it has.
    own_load(4, PAL_BODY);
    coil_repaint(HEXA_COIL_OFF);
}

u8 hexa_bg_coil_state(void) BANKED {
    hexa_bg_state_t *s = ST;
    if (s->coil_slot < HEXA_COIL_MAX || mark_row != 0xFF) return 0xFF;
    return s->coil_state;
}

u8 hexa_bg_coil_hits(u8 tx, u8 ty) BANKED {
    hexa_bg_state_t *s = ST;
    u8 seg, k;
    if (s->coil_state != HEXA_COIL_HOT || s->coil_slot < HEXA_COIL_MAX
        || mark_row != 0xFF) return 0;
    if (tx >= HEXA31_N || ty >= HEXA31_N) return 0;
    seg = hexa31_seg[(u16)ty * HEXA31_N + tx];
    if (!seg) return 0;
    for (k = 0; k < HEXA_COIL_MAX; ++k)
        if (s->coil_seg[k] == seg) return 1;
    return 0;
}

// Writes up to `budget` cells of the pose swap in progress (starting the
// next one when none is); returns the budget left.
static u8 pose_step(u8 budget) {
    hexa_bg_state_t *s = ST;
    while (budget) {
        u16 first, last;
        u8 list_pose;
        if (s->pose_limb == 0xFF) {
            u8 l;
            // A wind-up pose goes first: the head waits for it before it
            // strikes (enemy_hexa.c), and an attack or a rest can lag.
            for (l = 0; l < HEXA_BG_LIMBS; ++l)
                if (s->pose_want[l] == HEXA_POSE_TELEGRAPH
                    && s->pose_have[l] != HEXA_POSE_TELEGRAPH) break;
            if (l == HEXA_BG_LIMBS)
                for (l = 0; l < HEXA_BG_LIMBS; ++l)
                    if (s->pose_have[l] != s->pose_want[l]) break;
            if (l == HEXA_BG_LIMBS) return budget;
            s->pose_limb = l;
            pose_from = s->pose_have[l];
            pose_to = s->pose_want[l];
            s->pose_i = 0;
        }
        // The old pose's cells go back to idle first, then the new pose's
        // are written (a cell in both lists is written twice).
        list_pose = pose_from ? pose_from : pose_to;
        if (!list_pose) {
            s->pose_have[s->pose_limb] = 0;
            s->pose_limb = 0xFF;
            continue;
        }
        first = hexa31_pose_ofs[s->pose_limb];
        last = hexa31_pose_ofs[s->pose_limb + 1];
        while (budget && first + s->pose_i < last) {
            const u8 *c = &hexa31_pose_cells[(first + s->pose_i) << 2];
            if (pose_from) {
                u16 idx = (u16)c[1] * HEXA31_N + c[0];
                put_cell(c[0], c[1], hexa31_map[idx], live_attr(idx, c[0], c[1]));
            } else if (s->coil_state != HEXA_COIL_OFF && in_mark(c[0], c[1])) {
                put_cell(c[0], c[1], c[2], tint(c[3]));
            } else {
                put_cell(c[0], c[1], c[2], c[3]);
            }
            s->pose_i++;
            budget--;
        }
        if (first + s->pose_i < last) return 0;
        s->pose_i = 0;
        if (pose_from) {
            pose_from = 0;
            continue;
        }
        s->pose_have[s->pose_limb] = pose_to;
        s->pose_limb = 0xFF;
    }
    return 0;
}

static void coil_step(u8 budget) {
    hexa_bg_state_t *s = ST;
    while (budget && s->coil_slot < HEXA_COIL_MAX) {
        u8 seg = s->coil_seg[s->coil_slot];
        u16 r, end;
        if (!seg) {
            s->coil_slot++;
            s->coil_run = 0;
            continue;
        }
        r = hexa31_seg_ofs[seg - 1] + s->coil_run;
        end = hexa31_seg_ofs[seg];
        while (budget && r < end) {
            const u8 *run = &hexa31_seg_runs[r * 3];
            u16 idx = (u16)run[0] * HEXA31_N + run[1];
            u8 *p = map_addr(run[1], run[0]);
            u8 n = run[2];
            u8 cx = run[1];
            VBK_REG = 1;
            while (n--) {
                // A run never wraps a map row: the sanctum's origin is 0.
                set_vram_byte(p++, live_attr(idx++, cx++, run[0]));
            }
            VBK_REG = 0;
            budget = (budget > run[2]) ? (u8)(budget - run[2]) : 0;
            ++r;
            s->coil_run++;
        }
        if (r >= end) {
            s->coil_slot++;
            s->coil_run = 0;
        }
    }
    // The floor mark, row by row, after the segments. A marked cell keeps
    // the bank and flips of the tile it shows now, which may be a limb's
    // pose; clearing puts the idle art back, and the posed limbs are then
    // drawn again (below). The lane's cells are never written.
    while (budget && s->coil_slot >= HEXA_COIL_MAX && mark_row != 0xFF) {
        u16 idx = (u16)mark_row * HEXA31_N + mark_col;
        u8 *p = map_addr(mark_col, mark_row);
        VBK_REG = 1;
        while (budget && mark_col <= mark_x1) {
            if (mark_col < mark_gap0 || mark_col > mark_gap1) {
                if (s->coil_state == HEXA_COIL_OFF)
                    set_vram_byte(p, art_attr(idx, mark_col, mark_row));
                else
                    set_vram_byte(p, tint(get_vram_byte(p)));
                budget--;
            }
            p++;
            idx++;
            mark_col++;
        }
        VBK_REG = 0;
        if (mark_col > mark_x1) {
            mark_col = mark_x0;
            mark_row = (mark_row >= mark_y1) ? 0xFF : (u8)(mark_row + 1);
        }
    }
    if (s->coil_slot >= HEXA_COIL_MAX && mark_row == 0xFF
        && s->coil_state == HEXA_COIL_OFF) {
        u8 k;
        for (k = 0; k < HEXA_COIL_MAX; ++k) s->coil_seg[k] = 0;
        if (mark_on) {
            // The clear wrote idle attributes over any posed head in the
            // box: draw every posed head again (a swap in progress starts
            // over, so its old cells are put back and its new ones laid).
            for (k = 0; k < HEXA_BG_LIMBS; ++k) {
                if (s->pose_limb == k) s->pose_i = 0;
                else if (s->pose_have[k] && s->pose_have[k] == s->pose_want[k])
                    s->pose_have[k] = 0;
            }
        }
        mark_on = 0;
    }
}

void hexa_bg_tick(void) BANKED {
    hexa_bg_state_t *s = ST;
    u8 budget;
    // The warning flash: the lit segments blink between the body's colours
    // and the hot ones every 4 frames for the whole warning.
    if (s->coil_state == HEXA_COIL_WARN) {
        flash++;
        if ((flash & 3) == 0)
            flash_load((flash & 4) ? PAL_HOT : PAL_BODY);
    }
    budget = pose_step(CELL_BUDGET);
    if (budget) coil_step(budget);
}

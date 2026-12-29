#pragma bank 36
// Banks 1-34 are full or nearly so; new files live in bank 32 and up.
//
// Fold Star fractal bloom (#263 slice 2; spec
// docs/superpowers/specs/2026-11-27-fractal-tendril-variants.md §3.2-3.5).
//
// A Fold Star with depth N >= 2 replaces its echo beat with a tendril bloom
// drawn in BG tiles: four diagonal arms (level 1), two right-angle branches
// at each tip (level 2) and, at N = 3, two more at each of those tips
// (level 3). Each level is ghosted first (dotted, harmless), then grows one
// cell every 4 frames from the base out, each cell hot as it lands. After a
// hold the levels retract in reverse order, tip first, and a retracting
// cell is harmless at once.
//
// No new WRAM. The cells use the Folding Star tiles (render/fold_art.c) in
// colossus BG slots 55-59, which an ordinary room never shows; they are
// uploaded when a bloom starts. Every cell is derived from the core cell
// (ai_data[2], ai_data[3]), N and the phase clock, so nothing is stored per
// cell: wall clipping and the hit test walk the parent chain on demand.
#include <gb/gb.h>

#include "audio/sfx.h"
#include "core/types.h"
#include "game/enemy_ai.h"
#include "game/entity.h"
#include "game/fold_bloom.h"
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

#define ARM_CELLS 11
#define NO_PARENT 0xFF
#define CELL_NONE  0
#define CELL_GHOST 1
#define CELL_HOT   2

// One arm, the north-east one, in growth order. The other three are mirror
// images (x and/or y negated). Lengths per level are 3, 2, 1 cells.
static const i8 arm_dx[ARM_CELLS] = { 1, 2, 3, 2, 1, 4, 5, 0, 2, 6, 4 };
static const i8 arm_dy[ARM_CELLS] = { -1, -2, -3, -4, -5, -2, -1, -4, -6, -2, 0 };
static const u8 arm_level[ARM_CELLS] = { 1, 1, 1, 2, 2, 2, 2, 3, 3, 3, 3 };
static const u8 arm_step[ARM_CELLS] = { 1, 2, 3, 1, 2, 1, 2, 1, 1, 1, 1 };
// Cell kinds: 3 runs top-left to bottom-right, 4 the other diagonal.
static const u8 arm_kind[ARM_CELLS] = { 4, 4, 4, 3, 3, 3, 3, 4, 4, 4, 4 };
static const u8 arm_parent[ARM_CELLS] = {
    NO_PARENT, 0, 1, 2, 3, 2, 5, 4, 4, 6, 6
};
// [|dx|][|dy|] -> cell index in the arm, or NO_PARENT.
static const u8 cell_lookup[7][7] = {
    { 0xFF, 0xFF, 0xFF, 0xFF, 7,    0xFF, 0xFF },
    { 0xFF, 0,    0xFF, 0xFF, 0xFF, 4,    0xFF },
    { 0xFF, 0xFF, 1,    0xFF, 3,    0xFF, 8    },
    { 0xFF, 0xFF, 0xFF, 2,    0xFF, 0xFF, 0xFF },
    { 10,   0xFF, 5,    0xFF, 0xFF, 0xFF, 0xFF },
    { 0xFF, 6,    0xFF, 0xFF, 0xFF, 0xFF, 0xFF },
    { 0xFF, 0xFF, 9,    0xFF, 0xFF, 0xFF, 0xFF },
};
// Precompute 1 << level for the per-cell repaint loop.
static const u8 level_bit[4] = { 1, 2, 4, 8 };
static const u8 level_len[4] = { 0, 3, 2, 1 };
static const u8 level_ghost[4] = { 0, 24, 20, 20 };
static const u8 level_retract[4] = { 0, 12, 8, 8 };

#define ROOT_FRAMES 4
// Growth sparks (spec §3.3): a cell that turns hot while its level grows
// flashes the impact spark for SPARK_TTL frames. An arm repaints every 4
// frames and sparks at most once per repaint, so one star shows at most
// one spark per arm, four in all. Skipped below SPARK_MIN_FREE free entity
// slots, the same valve as the echo beat (enemy_foldstar.c).
#define SPARK_TTL 4
#define SPARK_MIN_FREE 10
#define HOLD_FRAMES 24

// Phase boundaries per depth n (index 0 unused). Each level is ghosted for
// level_ghost frames, then grows one cell every 4 frames; the hold follows
// the last level; levels retract in reverse order. These used to be rebuilt
// by a loop on every bloom frame, which cost about a third of the bloom's
// per-frame time (#707). The values are that loop, evaluated:
//   t = ROOT_FRAMES; for l in 1..n: ghost[l] = t; t += level_ghost[l];
//     grow[l] = t; t += level_len[l] * 4;  hold = t; t += HOLD_FRAMES;
//   for l in n..1: retract[l] = t; t += level_retract[l];  total = t.
// scripts/test_fold_bloom_plan.py re-derives them from the tables above.
typedef struct {
    u8 ghost[4];
    u8 grow[4];
    u8 retract[4];
    u8 hold;
    u8 total;
} bloom_plan_t;

static const bloom_plan_t bloom_plans[4] = {
    { { 0, 0, 0, 0 },   { 0, 0, 0, 0 },    { 0, 0, 0, 0 },      0,  0 },
    { { 0, 4, 0, 0 },   { 0, 28, 0, 0 },   { 0, 64, 0, 0 },    40, 76 },
    { { 0, 4, 40, 0 },  { 0, 28, 60, 0 },  { 0, 100, 92, 0 },  68, 112 },
    { { 0, 4, 40, 68 }, { 0, 28, 60, 88 }, { 0, 132, 124, 116 }, 92, 144 },
};
#define PLAN(e) (&bloom_plans[FOLD_DEPTH(e) & 3])

static u8 cell_state(const bloom_plan_t *p, u8 cell, u8 u) {
    u8 l = arm_level[cell], s = arm_step[cell];
    if (u < p->ghost[l]) return CELL_NONE;
    if (u < p->grow[l]) return CELL_GHOST;
    if (u < p->retract[l])
        return (u8)(u - p->grow[l]) >= (u8)((s - 1) << 2) ? CELL_HOT : CELL_GHOST;
    if ((u8)(u - p->retract[l]) >= (u8)((level_len[l] - s + 1) << 2))
        return CELL_NONE;
    return CELL_GHOST;
}

// Only plain floor carries a tendril: its restore is the room tile with the
// floor palette (or the puzzle's own floor palette). paint_arm inlines the
// same rule in u8 for speed (#707); keep the two in step.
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

static void cell_pos(entity_t *e, u8 arm, u8 cell, i16 *tx, i16 *ty) {
    i8 dx = arm_dx[cell], dy = arm_dy[cell];
    if (arm & 1) dx = (i8)-dx;
    if (arm & 2) dy = (i8)-dy;
    *tx = (i16)e->ai_data[2] + dx;
    *ty = (i16)e->ai_data[3] + dy;
}

static void stamp(u8 tx, u8 ty, u8 st, u8 kind) {
    u8 tile, attr;
    u8 mx = ROOM_BG_MAP_X(tx), my = ROOM_BG_MAP_Y(ty);
    // #1291: every state is drawn on this cell's own floor palette; the
    // tendril tiles are composed over the floor tile (render/fold_art.c).
    tile = room_tile_at_px((i16)tx << 3, (i16)ty << 3);
    attr = PUZZLE_ATTR_OVERRIDE(tx, ty, tile);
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

// Bit l set when some level-l cell changes state at aligned frame t, per
// depth, indexed by t / 4 (t = 0 .. 144). Cells only change on 4-frame
// boundaries, so most boundaries change nothing. Evaluated from the plan:
// l changes at t == ghost[l], at grow[l] <= t < grow[l] + 4 * level_len[l],
// and at retract[l] <= t <= retract[l] + level_retract[l]. It was a loop on
// every bloom frame (#707); scripts/test_fold_bloom_plan.py re-derives it.
#define CHANGE_STEPS 37
static const u8 change_mask[4][CHANGE_STEPS] = {
    { 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0 },
    { 0, 2, 0, 0, 0, 0, 0, 2, 2, 2, 0, 0, 0, 0, 0, 0, 2, 2, 2, 2, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0 },
    { 0, 2, 0, 0, 0, 0, 0, 2, 2, 2, 4, 0, 0, 0, 0, 4, 4, 0, 0, 0, 0, 0, 0, 4, 4, 6, 2, 2, 2, 0, 0, 0, 0, 0, 0, 0, 0 },
    { 0, 2, 0, 0, 0, 0, 0, 2, 2, 2, 4, 0, 0, 0, 0, 4, 4, 8, 0, 0, 0, 0, 8, 0, 0, 0, 0, 0, 0, 8, 8, 12, 4, 6, 2, 2, 2 },
};

// Draw the cells of one arm whose state differs between aligned frames
// `was` and `t` (every live cell when force is set). Cells past a wall are
// never drawn. One arm per frame keeps the cost to at most 11 cells. Only a
// level that changes at t is re-evaluated; the others still walk the floor
// check, since a deeper cell needs its parent on floor. Cells are u8 (a room
// is at most 31 cells across), which SDCC handles far faster than i16.
static void paint_arm(entity_t *e, const bloom_plan_t *p, u8 arm, u8 t, u8 was,
                      u8 force) {
    u8 c, top, mask, cx, cy, wmax, hmax, spark = !force;
    u8 ok[ARM_CELLS];
    if (force) {
        mask = 0x0E;
        top = FOLD_DEPTH(e);
    } else {
        mask = change_mask[FOLD_DEPTH(e) & 3][t >> 2];
        if (!mask) return;
        top = (mask & 8) ? 3 : (mask & 4) ? 2 : 1;
    }
    cx = e->ai_data[2];
    cy = e->ai_data[3];
    wmax = (u8)((room_world_width >> 3) - 1);
    hmax = (u8)((room_world_height >> 3) - 1);
    for (c = 0; c < ARM_CELLS; ++c) {
        u8 l = arm_level[c], tx, ty, st, kind, tile;
        i8 dx, dy;
        ok[c] = 0;
        if (l > top) break;
        if (arm_parent[c] != NO_PARENT && !ok[arm_parent[c]]) continue;
        dx = arm_dx[c];
        dy = arm_dy[c];
        if (arm & 1) dx = (i8)-dx;
        if (arm & 2) dy = (i8)-dy;
        // A negative offset wraps past wmax/hmax and fails the bounds test.
        tx = (u8)(cx + (u8)dx);
        ty = (u8)(cy + (u8)dy);
        if (!tx || !ty || tx >= wmax || ty >= hmax) continue;
        if (room_puzzle_kind == PUZZLE_PHASE_GATE && ty == room_puzzle_visual_y)
            continue;
        tile = room_tile_at_px((i16)tx << 3, (i16)ty << 3);
        if (tile != BGT_FLOOR && tile != BGT_FLOOR2 && tile != BGT_FLOOR3)
            continue;
        ok[c] = 1;
        if (!(mask & level_bit[l])) continue;
        st = cell_state(p, c, t);
        if (!force && st == cell_state(p, c, was)) continue;
        kind = arm_kind[c];
        if ((arm == 1) || (arm == 2)) kind = (u8)(7 - kind);
        stamp(tx, ty, st, kind);
        // Only growth makes a cell hot; the hold's forced repaint never sparks.
        if (spark && st == CELL_HOT) {
            spark = 0;
            if (entity_free_slots() >= SPARK_MIN_FREE)
                fx_spawn(SPR_FX_IMPACT, 0x06, (i16)((u16)tx << 3) - 4,
                         (i16)((u16)ty << 3) - 4, SPARK_TTL);
        }
    }
}

// Arm k repaints on frames where (u & 3) == k, so what it shows at frame u
// is the state at this aligned frame. The hit test uses the same time, so
// a cell hurts exactly while it is drawn hot.
static u8 arm_time(u8 arm, u8 u) {
    return (u < arm) ? 0 : (u8)((u8)(u - arm) & 0xFC);
}

static u8 on_vein(u8 kind, u8 relx, u8 rely) {
    i8 d;
    if (kind == 3) d = (i8)((i8)relx - (i8)rely);
    else d = (i8)((i8)relx + (i8)rely - 7);
    if (d < 0) d = (i8)-d;
    return d <= 1;
}

// Is pixel (px, py) on a hot tendril cell of e?
static u8 sample_hot(entity_t *e, const bloom_plan_t *p, u8 u, i16 px, i16 py) {
    i16 dx, dy;
    u8 ax, ay, arm = 0, c, kind;
    if (px < 0 || py < 0) return 0;
    dx = (px >> 3) - (i16)e->ai_data[2];
    dy = (py >> 3) - (i16)e->ai_data[3];
    if (dx < 0) { arm |= 1; dx = -dx; }
    if (dy > 0) { arm |= 2; } else dy = -dy;
    if (dx > 6 || dy > 6) return 0;
    ax = (u8)dx;
    ay = (u8)dy;
    c = cell_lookup[ax][ay];
    if (c == NO_PARENT || arm_level[c] > FOLD_DEPTH(e)) return 0;
    if (cell_state(p, c, arm_time(arm, u)) != CELL_HOT) return 0;
    {
        // The cell and every cell between it and the core must be floor.
        u8 k = c;
        while (k != NO_PARENT) {
            i16 tx, ty;
            cell_pos(e, arm, k, &tx, &ty);
            if (!plain_floor(tx, ty)) return 0;
            k = arm_parent[k];
        }
    }
    kind = arm_kind[c];
    if ((arm == 1) || (arm == 2)) kind = (u8)(7 - kind);
    return on_vein(kind, (u8)(px & 7), (u8)(py & 7));
}

static u8 touches_player(entity_t *e, const bloom_plan_t *p, u8 u) {
    i16 x = player.x, y = player.y;
    if (sample_hot(e, p, u, x + 8, y + 12)) return 1;
    if (sample_hot(e, p, u, x + 5, y + 10)) return 1;
    if (sample_hot(e, p, u, x + 11, y + 10)) return 1;
    if (sample_hot(e, p, u, x + 5, y + 14)) return 1;
    return sample_hot(e, p, u, x + 11, y + 14);
}

// Enemies other than Fold Stars that are awake on camera, stopping at the
// valve. Once per beat, never per frame.
static u8 room_is_busy(void) {
    u8 i, n = 0;
    if (!FOLD_BLOOM_BUSY) return 0;
    for (i = 0; i < MAX_ENTITIES; ++i) {
        entity_t *o = &entities[i];
        if (o->type != ENT_ENEMY
            || (o->flags & (EF_ACTIVE | EF_ALIVE | EF_ON_SCREEN))
               != (EF_ACTIVE | EF_ALIVE | EF_ON_SCREEN)
            || o->ai_data[0] == ENEMY_FOLD_STAR) continue;
        if (++n >= FOLD_BLOOM_BUSY) return 1;
    }
    return 0;
}

u8 fold_bloom_begin(entity_t *e) BANKED {
    i16 cx, cy;
    if (FOLD_DEPTH(e) < 2) return 0;
    // Boss rooms own the colossus slots for their own art.
    if (procgen_current_room_is_boss || run_state_was_cleared_boss()) return 0;
    if (room_is_busy()) return 0;
    cx = (e->x + 4) >> 3;
    cy = (e->y + 4) >> 3;
    if (cx < 1 || cy < 1 || cx > 62 || cy > 62) return 0;
    // The core snaps to its cell and holds still while the arms are out.
    e->x = (ppos_t)(cx << 3);
    e->y = (ppos_t)(cy << 3);
    e->ai_data[2] = (u8)cx;
    e->ai_data[3] = (u8)cy;
    fold_art_load();      // the tendril and laser cells (#1291)
    e->ai_data[5] |= FOLD_BLOOMING;
    sfx_play(SFX_TICK);
    return PLAN(e)->total;
}

void fold_bloom_tick(entity_t *e) BANKED {
    const bloom_plan_t *p = PLAN(e);
    u8 u;
    // ai_data[1] counts down from total - 1 to 0.
    u = (u8)(p->total - 1 - e->ai_data[1]);
    {
        u8 arm = (u8)(u & 3), t = (u8)(u & 0xFC);
        if (t >= 4) {
            // The hold repaints every live cell once: a Leybeam ending or
            // the map screen redraws the room and would eat live cells.
            paint_arm(e, p, arm, t, (u8)(t - 4), t == p->hold);
        }
        if (!arm) {
            u8 l;
            for (l = 2; l <= FOLD_DEPTH(e); ++l)
                if (u == p->ghost[l]) sfx_play(SFX_TICK);
        }
    }
    if (u >= p->grow[1] && u < p->retract[1]
        && player.iframes == 0 && player.hp && !death_timer
        && touches_player(e, p, u)) {
        // Leybeam rule: one half-heart, ordinary i-frames, never the last.
        if (player.hp > 1) player.hp--;
        player.iframes = 20;
        hud_redraw_hp();
        sfx_play(SFX_HURT);
    }
}

void fold_bloom_end(entity_t *e) BANKED {
    const bloom_plan_t *p = PLAN(e);
    u8 arm;
    // The last boundary: the level-1 base cells go back to the room tile.
    // Every arm has already drawn the boundary before it.
    for (arm = 0; arm < 4; ++arm)
        paint_arm(e, p, arm, p->total, (u8)(p->total - 4), 0);
    e->ai_data[5] &= (u8)~FOLD_BLOOMING;
}

// A star that falls asleep (its camera sector left behind) is not updated,
// so a bloom it was drawing would stay painted, inert, until it woke (#1093).
// fold_bloom_end only repaints the cells that change on the last boundary;
// mid-bloom the deeper levels are still out. At t = total every cell's state
// is CELL_NONE, so a forced repaint there restores them all.
void fold_bloom_abort(entity_t *e) BANKED {
    const bloom_plan_t *p = PLAN(e);
    u8 arm;
    for (arm = 0; arm < 4; ++arm)
        paint_arm(e, p, arm, p->total, p->total, 1);
    e->ai_data[5] &= (u8)~FOLD_BLOOMING;
}

// A wide room's camera-sector refresh clears EF_ON_SCREEN on far bodies, and
// the entity pass then skips them. A sleeping Fold Star mid-bloom or
// mid-laser would leave its cells painted, inert and harmless, until it woke
// (#1093), and would keep every other star's bloom and laser waiting
// (fold_laser_room_busy). End both here, as entity_kill ends a laser. Runs
// only on a sector change; bank 7's refresh has no room for it.
void fold_star_sleep_sweep(void) BANKED {
    u8 i;
    for (i = 0; i < MAX_ENTITIES; ++i) {
        entity_t *e = &entities[i];
        if (e->type != ENT_ENEMY || (e->flags & EF_ON_SCREEN)
            || !(e->flags & EF_ACTIVE)
            || e->ai_data[0] != ENEMY_FOLD_STAR) continue;
        if (e->ai_data[5] & FOLD_BLOOMING) fold_bloom_abort(e);
        if (e->ai_data[5] & FOLD_LASING) fold_laser_abort(e);
    }
}

// A star killed mid-bloom (#1290) left every painted tendril cell on the
// map: entity_kill ended only a laser. Both aborts repaint every cell their
// effect can reach, so they work at any phase and fractal level.
void fold_star_kill_cleanup(entity_t *e) BANKED {
    if (e->ai_data[5] & FOLD_BLOOMING) fold_bloom_abort(e);
    if (e->ai_data[5] & FOLD_LASING) fold_laser_abort(e);
}

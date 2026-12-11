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
// No new art and no new WRAM. The cells reuse the Mire Heart root tiles in
// the nine colossus BG slots, which an ordinary room never shows; they are
// uploaded when a bloom starts. Every cell is derived from the core cell
// (ai_data[2], ai_data[3]), N and the phase clock, so nothing is stored per
// cell: wall clipping and the hit test walk the parent chain on demand.
#include <gb/gb.h>

#include "audio/sfx.h"
#include "core/types.h"
#include "game/entity.h"
#include "game/fold_bloom.h"
#include "game/fold_depth.h"
#include "game/player.h"
#include "game/procgen.h"
#include "game/puzzle.h"
#include "game/room.h"
#include "game/run_state.h"
#include "render/hud.h"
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
// Mire root kinds: 3 runs top-left to bottom-right, 4 the other diagonal.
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
static const u8 level_len[4] = { 0, 3, 2, 1 };
static const u8 level_ghost[4] = { 0, 24, 20, 20 };
static const u8 level_retract[4] = { 0, 12, 8, 8 };

#define ROOT_FRAMES 4
#define HOLD_FRAMES 24

// Phase boundaries for depth n, filled on demand (stack only).
typedef struct {
    u8 ghost[4];
    u8 grow[4];
    u8 retract[4];
    u8 hold;
    u8 total;
} bloom_plan_t;

static void plan(u8 n, bloom_plan_t *p) {
    u8 t = ROOT_FRAMES, l;
    for (l = 1; l <= n; ++l) {
        p->ghost[l] = t;
        t = (u8)(t + level_ghost[l]);
        p->grow[l] = t;
        t = (u8)(t + (u8)(level_len[l] << 2));
    }
    p->hold = t;
    t = (u8)(t + HOLD_FRAMES);
    for (l = n; l; --l) {
        p->retract[l] = t;
        t = (u8)(t + level_retract[l]);
    }
    p->total = t;
}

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
// floor palette (or the puzzle's own floor palette).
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

static void stamp(i16 tx, i16 ty, u8 st, u8 kind) {
    u8 tile, attr;
    u8 mx = ROOM_BG_MAP_X(tx), my = ROOM_BG_MAP_Y(ty);
    if (st == CELL_HOT) {
        tile = (u8)(BGT_COLOSSUS_VOID + kind);
        attr = BGPAL_CRYSTAL;
    } else if (st == CELL_GHOST) {
        tile = BGT_COLOSSUS_VOID;
        attr = BGPAL_WALL;
    } else {
        tile = room_tile_at_px(tx << 3, ty << 3);
        attr = PUZZLE_ATTR_OVERRIDE((u8)tx, (u8)ty, tile);
        if (attr == 0xFF) attr = BGPAL_FLOOR;
    }
    VBK_REG = 0;
    set_bkg_tiles(mx, my, 1, 1, &tile);
    VBK_REG = 1;
    set_bkg_tiles(mx, my, 1, 1, &attr);
    VBK_REG = 0;
}

// Bit l set when some level-l cell changes state at aligned frame t. Cells
// only change on 4-frame boundaries, so most boundaries change nothing.
static u8 changing_levels(const bloom_plan_t *p, u8 n, u8 t) {
    u8 l, mask = 0;
    for (l = 1; l <= n; ++l) {
        u8 len4 = (u8)(level_len[l] << 2);
        if (t == p->ghost[l]
            || (t >= p->grow[l] && t < (u8)(p->grow[l] + len4))
            || (t >= p->retract[l] && t <= (u8)(p->retract[l] + level_retract[l])))
            mask |= (u8)(1 << l);
    }
    return mask;
}

// Draw the cells of one arm whose state differs between aligned frames
// `was` and `t` (every live cell when force is set). Cells past a wall are
// never drawn. One arm per frame keeps the cost to at most 11 cells.
static void paint_arm(entity_t *e, const bloom_plan_t *p, u8 arm, u8 t, u8 was,
                      u8 force) {
    u8 c, n = FOLD_DEPTH(e), top = n;
    u8 ok[ARM_CELLS];
    if (!force) {
        u8 mask = changing_levels(p, n, t);
        if (!mask) return;
        top = (mask & 8) ? 3 : (mask & 4) ? 2 : 1;
    }
    for (c = 0; c < ARM_CELLS; ++c) {
        i16 tx, ty;
        u8 st, kind;
        ok[c] = 0;
        if (arm_level[c] > top) break;
        if (arm_parent[c] != NO_PARENT && !ok[arm_parent[c]]) continue;
        cell_pos(e, arm, c, &tx, &ty);
        if (!plain_floor(tx, ty)) continue;
        ok[c] = 1;
        st = cell_state(p, c, t);
        if (!force && st == cell_state(p, c, was)) continue;
        kind = arm_kind[c];
        if ((arm == 1) || (arm == 2)) kind = (u8)(7 - kind);
        stamp(tx, ty, st, kind);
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

u8 fold_bloom_begin(entity_t *e) BANKED {
    bloom_plan_t p;
    i16 cx, cy;
    if (FOLD_DEPTH(e) < 2) return 0;
    // Boss rooms own the colossus slots for their own art.
    if (procgen_current_room_is_boss || run_state_was_cleared_boss()) return 0;
    cx = (e->x + 4) >> 3;
    cy = (e->y + 4) >> 3;
    if (cx < 1 || cy < 1 || cx > 62 || cy > 62) return 0;
    // The core snaps to its cell and holds still while the arms are out.
    e->x = (ppos_t)(cx << 3);
    e->y = (ppos_t)(cy << 3);
    e->ai_data[2] = (u8)cx;
    e->ai_data[3] = (u8)cy;
    tiles_load_colossus_bg(4);   // the Mire root bud and vein tiles
    e->ai_data[5] |= FOLD_BLOOMING;
    sfx_play(SFX_TICK);
    plan(FOLD_DEPTH(e), &p);
    return p.total;
}

void fold_bloom_tick(entity_t *e) BANKED {
    bloom_plan_t p;
    u8 u;
    plan(FOLD_DEPTH(e), &p);
    // ai_data[1] counts down from total - 1 to 0.
    u = (u8)(p.total - 1 - e->ai_data[1]);
    {
        u8 arm = (u8)(u & 3), t = (u8)(u & 0xFC);
        if (t >= 4) {
            // The hold repaints every live cell once: a Leybeam ending or
            // the map screen redraws the room and would eat live cells.
            paint_arm(e, &p, arm, t, (u8)(t - 4), t == p.hold);
        }
        if (!arm) {
            u8 l;
            for (l = 2; l <= FOLD_DEPTH(e); ++l)
                if (u == p.ghost[l]) sfx_play(SFX_TICK);
        }
    }
    if (u >= p.grow[1] && u < p.retract[1]
        && player.iframes == 0 && player.hp && !death_timer
        && touches_player(e, &p, u)) {
        // Leybeam rule: one half-heart, ordinary i-frames, never the last.
        if (player.hp > 1) player.hp--;
        player.iframes = 20;
        hud_redraw_hp();
        sfx_play(SFX_HURT);
    }
}

void fold_bloom_end(entity_t *e) BANKED {
    bloom_plan_t p;
    u8 arm;
    plan(FOLD_DEPTH(e), &p);
    // The last boundary: the level-1 base cells go back to the room tile.
    // Every arm has already drawn the boundary before it.
    for (arm = 0; arm < 4; ++arm)
        paint_arm(e, &p, arm, p.total, (u8)(p.total - 4), 0);
    e->ai_data[5] &= (u8)~FOLD_BLOOMING;
}

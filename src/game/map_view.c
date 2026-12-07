#pragma bank 33
// Dungeon Compass scrolling (#436): the view origin, its d-pad limits and
// the off-screen ! mark. See map_frame.h. Lives in bank 33 because the grid's
// bank 10 is full; the grid calls back here for the ! cell and edge mark.
#include <gb/gb.h>
#include <gb/cgb.h>
#include "core/types.h"
#include "game/dungeon_director.h"
#include "game/law_lock.h"
#include "game/map_frame.h"
#include "game/map_slides.h"
#include "game/run_state.h"
#include "render/palette.h"
#include "render/tiles.h"

BANKREF(map_view_init)

i8 map_view_vx;
i8 map_view_vy;
i8 map_view_lo_x, map_view_hi_x, map_view_lo_y, map_view_hi_y;
u8 map_goal_mark_x;   // set by every grid draw (no home-bank initializer)
u8 map_goal_mark_y;
u8 map_frame_ox;
u8 map_view_goal;      // telemetry: the ! cell of the last init
u8 map_view_here;      // telemetry: the hero's cell of the last init

// The ! cell: the director's next goal, or the Law altar when the route
// must flip the Law first. 0xFF when there is none.
u8 map_goal_cell(void) BANKED {
    u8 g = dungeon_director_goal_cell();
    if (law_lock_active() && law_lock_waypoint != 0xFF) g = law_lock_waypoint;
    return g;
}

// Exactly the cells the grid draws: knowledge the player already has.
static u8 cell_known(u8 i, u8 size, u8 here, u8 goal) {
    return (i == here || i == goal || run_state_dungeon_cell_seen(i)
        || (i == (u8)(size - 1)
            && run_state_dungeon_cell_seen((u8)(size - 2)))) ? 1 : 0;
}

// Screen column of cell i in the snake layout (odd rows run east to west).
static u8 cell_col(u8 i) {
    u8 r = (u8)(i / DUNGEON_GRID_W);
    u8 c = (u8)(i % DUNGEON_GRID_W);
    return (r & 1) ? (u8)((DUNGEON_GRID_W - 1) - c) : c;
}

static void view_apply(void) {
    map_view_dx = (u8)((i8)((i8)map_frame_ox - map_view_vx) * 3);
    map_view_dy = (u8)((i8)((i8)map_frame_oy - map_view_vy) * 3);
}

static i8 clamp8(i8 v, i8 lo, i8 hi) {
    if (v < lo) return lo;
    if (v > hi) return hi;
    return v;
}

// Views that keep the known span, plus the margin, in sight: every view
// containing it when it fits, every view inside it when it does not.
static void axis_limits(i8 k0, i8 k1, u8 w, i8 *lo, i8 *hi) {
    i8 a = (i8)(k0 - MAP_SCROLL_MARGIN);
    i8 b = (i8)(k1 + MAP_SCROLL_MARGIN - (i8)(w - 1));
    if (a < b) { *lo = a; *hi = b; }
    else { *lo = b; *hi = a; }
}

// Opening view on one axis: the old hero lead (#328), moved just enough to
// show the ! too (the window is as big as the layout, so both always fit).
// The scroll limits then grow to include it: it is on screen anyway.
static i8 axis_start(i8 hero, i8 goal, u8 w, i8 *lo, i8 *hi) {
    i8 v = clamp8((i8)(hero - MAP_VIEW_LEAD), 0, MAP_FRAME_PAD);
    if (goal >= 0) {
        i8 mn = hero < goal ? hero : goal;
        i8 mx = hero < goal ? goal : hero;
        v = clamp8(v, (i8)(mx - (i8)(w - 1)), mn);
    }
    if (v < *lo) *lo = v;
    if (v > *hi) *hi = v;
    return v;
}

void map_view_init(u8 ox, u8 oy) BANKED {
    u8 size = run_state_dungeon_size();
    u8 here = run_state_dungeon_cell();
    u8 goal = map_goal_cell();
    i8 x0 = 127, x1 = -128, y0 = 127, y1 = -128;
    i8 gc = -1, gr = -1;
    u8 i;
    map_frame_ox = ox;
    map_view_goal = goal;
    map_view_here = here;
    map_frame_oy = oy;
    for (i = 0; i < size; ++i) {
        i8 c, r;
        if (!cell_known(i, size, here, goal)) continue;
        c = (i8)(cell_col(i) + ox);
        r = (i8)(i / DUNGEON_GRID_W + oy);
        if (c < x0) x0 = c;
        if (c > x1) x1 = c;
        if (r < y0) y0 = r;
        if (r > y1) y1 = r;
    }
    if (goal < size) {
        gc = (i8)(cell_col(goal) + ox);
        gr = (i8)(goal / DUNGEON_GRID_W + oy);
    }
    axis_limits(x0, x1, MAP_VIEW_W, &map_view_lo_x, &map_view_hi_x);
    axis_limits(y0, y1, MAP_VIEW_H, &map_view_lo_y, &map_view_hi_y);
    map_view_vx = axis_start((i8)(cell_col(here) + ox), gc, MAP_VIEW_W,
        &map_view_lo_x, &map_view_hi_x);
    map_view_vy = axis_start((i8)(here / DUNGEON_GRID_W + oy), gr, MAP_VIEW_H,
        &map_view_lo_y, &map_view_hi_y);
    view_apply();
}

static const u8 blank_row[20] = { 0 };
#if BGT_VOID != 0 || BGPAL_FLOOR != 0
#error "blank_row assumes BGT_VOID and BGPAL_FLOOR are 0"
#endif

u8 map_view_scroll(u8 pressed) BANKED {
    i8 vx = map_view_vx, vy = map_view_vy;
    u8 y;
    if (run_state.world_mode || RUN_ROOM_IS_TOWN(run_state.room_counter))
        return 0;
    if (pressed & J_LEFT) vx--;
    if (pressed & J_RIGHT) vx++;
    if (pressed & J_UP) vy--;
    if (pressed & J_DOWN) vy++;
    vx = clamp8(vx, map_view_lo_x, map_view_hi_x);
    vy = clamp8(vy, map_view_lo_y, map_view_hi_y);
    if (vx == map_view_vx && vy == map_view_vy) return 0;
    map_view_vx = vx;
    map_view_vy = vy;
    view_apply();
    // Redraw rows 1..16 (row 0 holds the heading, row 17 the legend).
    // BGT_VOID and BGPAL_FLOOR are both 0: one ROM row of zeros, no stack.
    for (y = 1; y < 17; ++y) {
        VBK_REG = 0; set_bkg_tiles(0, y, 20, 1, blank_row);
        VBK_REG = 1; set_bkg_tiles(0, y, 20, 1, blank_row);
    }
    VBK_REG = 0;
    map_slides_reset();
    map_draw_dungeon_grid();
    return 1;
}

// A ! scrolled off screen leaves a small ! on the edge facing it, on its
// row or column, on tiles nothing else uses: row 1 (north), columns 0 and
// 18 (west, east; rows 1..15 include the south corners), and for due south
// the row-16 gaps between the SHOP (x0..4), RIFT (x6..10) and LAW
// (x15..18) keys. Drawn after the LAW key so nothing paints over it.
static const u8 south_x[6] = { 5, 5, 5, 11, 13, 14 };   // by node column

void map_goal_edge_mark(u8 x, u8 y) BANKED {
    i8 sx = (i8)x, sy = (i8)y;
    u8 ix, iy;
    u8 mark = BGT_MAP_SIGIL, pal = BGPAL_CRYSTAL;
    if (sx >= 1 && sx <= MAP_VIEW_MAX_X && sy >= 2 && sy <= MAP_VIEW_MAX_Y)
        return;
    ix = (u8)(sx < 1 ? 0 : sx > MAP_VIEW_MAX_X ? 18 : sx);
    iy = (u8)(sy < 2 ? 1 : sy > MAP_VIEW_MAX_Y ? 15 : sy);
    if (iy == 15 && ix != 0 && ix != 18) {
        iy = 16;
        ix = south_x[(u8)((u8)(ix - 1) / 3)];
    }
    VBK_REG = 0; set_bkg_tiles(ix, iy, 1, 1, &mark);
    VBK_REG = 1; set_bkg_tiles(ix, iy, 1, 1, &pal);
    VBK_REG = 0;
    map_goal_mark_x = ix;
    map_goal_mark_y = iy;
}

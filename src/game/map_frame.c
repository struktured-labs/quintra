#pragma bank 10
#include <gb/gb.h>
#include <gb/cgb.h>
#include "core/types.h"
#include "game/stage_perk.h"
#include "game/dungeon_director.h"
#include "game/law_lock.h"
#include "game/map_frame.h"
#include "game/map_marks.h"
#include "game/map_slides.h"
#include "game/run_state.h"
#include "game/secret_merchant.h"
#include "render/palette.h"
#include "render/tiles.h"

// The dungeon Compass grid, drawn through the view shift of map_frame.h.

// The grid's own tile writer. It lives here with the grid (moved out of
// map.c so bank 7 keeps its headroom) and knows only the dungeon marks.
static u8 map_attr(u8 tile) {
    if (tile >= BGT_MAP_BIG_GOAL && tile < BGT_MAP_BIG_GOAL + 4)
        return BGPAL_CRYSTAL;
    if (tile >= BGT_MAP_BIG_CACHE && tile < BGT_MAP_BIG_CACHE + 4)
        return BGPAL_DOOR;
    if (tile >= BGT_MAP_BIG_SHOP && tile < BGT_MAP_BIG_SHOP + 4) return 5;
    if (tile >= BGT_MAP_BIG_HERE && tile < BGT_MAP_BIG_HERE + 4) return 7;
    if (tile >= BGT_MAP_BIG_BOSS && tile < BGT_MAP_BIG_BOSS + 4)
        return BGPAL_CRACK;
    return BGPAL_FLOOR;
}

static void map_put_attr(u8 x, u8 y, u8 tile, u8 attr) {
    VBK_REG = 0; set_bkg_tiles(x, y, 1, 1, &tile);
    VBK_REG = 1; set_bkg_tiles(x, y, 1, 1, &attr);
    VBK_REG = 0;
}

static void map_put(u8 x, u8 y, u8 tile) {
    map_put_attr(x, y, tile, map_attr(tile));
}

static void map_big_node(u8 x, u8 y, u8 base) {
    map_put(x, y, base);
    map_put((u8)(x + 1), y, (u8)(base + 1));
    map_put(x, (u8)(y + 1), (u8)(base + 2));
    map_put((u8)(x + 1), (u8)(y + 1), (u8)(base + 3));
}

void map_draw_dungeon_grid(void) BANKED {
    //  0 - 1 - 2 - 3 - 4 - 5
    //                      |
    // 11 -10 - 9 - 8 - 7 - 6
    // |
    // 12 -13 -14 -15 -16 -17
    //                      |
    // 23 -22 -21 -20 -19 -18
    // |
    // 24 -25 -26 -27 -28 -29
    // Two tiles per room plus one tile per link fills a 17x14 region: nearly
    // the complete LCD instead of a miniature left-hand diagram. The same
    // 6x5 topology stays compressed and abstract, but a room is now a
    // glance-readable 16x16 node with a large YOU, GOAL, or BOSS mark.
    // These are the positions with no shift. The screen is a 6x5 window
    // that follows the hero (map_frame.h), so every node is drawn dx, dy
    // tiles away and skipped when that lands outside the window (#328).
    static const u8 gx[MAX_DUNGEON_CELLS] = {
        1, 4, 7, 10, 13, 16,
        16, 13, 10, 7, 4, 1,
        1, 4, 7, 10, 13, 16,
        16, 13, 10, 7, 4, 1,
        1, 4, 7, 10, 13, 16
    };
    static const u8 gy[MAX_DUNGEON_CELLS] = {
        2, 2, 2, 2, 2, 2,
        5, 5, 5, 5, 5, 5,
        8, 8, 8, 8, 8, 8,
        11, 11, 11, 11, 11, 11,
        14, 14, 14, 14, 14, 14
    };
    u8 i, j;
    u8 dx, dy;
    u8 size = run_state_dungeon_size();
    u8 here = run_state_dungeon_cell();
    u8 next_trial = map_goal_cell();
    u8 route_dir = dungeon_director_direction_from(here);
    u8 route_next = (route_dir == DIR_NONE) ? 0xFF
        : run_state_dungeon_cell_neighbor(here, route_dir);
    u8 law = law_lock_active();
    u8 cache_cell = run_state_dungeon_cache_cell();
    u8 cache_done = (run_state.dungeon_phase
        & RUN_FARFOLD_CACHE_BIT) ? 1 : 0;
    stage_perk_compass(cache_cell, cache_done);   // Seeker tier (#256)
    dx = map_view_dx;
    dy = map_view_dy;
    map_goal_mark_x = map_goal_mark_y = 0xFF;
    for (i = 0; i < size; ++i) {
        u8 seen = run_state_dungeon_cell_seen(i);
        // The boss node appears once you are in the room that holds its
        // door. The corridor to it still waits until that room is entered.
        u8 boss_hint = (i == (u8)(size - 1)
            && run_state_dungeon_cell_seen((u8)(size - 2)));
        u8 icon;
        u8 x = (u8)(gx[i] + dx);
        u8 y = (u8)(gy[i] + dy);
        u8 draw = (i == here || seen || (i == next_trial)
            || boss_hint) ? 1 : 0;
        if (!draw) continue;
        if (x > MAP_VIEW_MAX_X || y > MAP_VIEW_MAX_Y) continue;
        // Every mark this cell holds: the hero, the earned GOAL, the boss
        // hint, a charted cache, an unclaimed shrine or the visited shop.
        // One mark is drawn as before; two or more take turns (#264).
        icon = map_dungeon_node_icon(i, here, next_trial,
            (u8)((seen ? 1 : 0) | (boss_hint ? 2 : 0)
                | ((seen && i == cache_cell && !cache_done) ? 4 : 0)),
            x, y);
        map_big_node(x, y, icon);
        // A charted altar wears the current Law colour in its lower half.
        if (law && seen && icon == BGT_MAP_BIG_ROOM)
            law_lock_map_altar(x, y, i);
    }
    // The found Veil host wears the small coin in its node's corner (the
    // public merchant keeps the big coin); a Chime-heard host is dim.
    {
        u8 v = secret_merchant_map_cell();
        u8 c = (u8)(v & 0x7F);
        if (v != 0xFF && c < size) {
            u8 x = (u8)(gx[c] + dx);
            u8 y = (u8)(gy[c] + dy);
            if (x <= MAP_VIEW_MAX_X && y <= MAP_VIEW_MAX_Y)
                map_overlay_put((u8)(x + 1), (u8)(y + 1), BGT_MAP_SHOP,
                    (v & 0x80) ? BGPAL_WALL : 5);
        }
    }
    // Depth numbers appear only for rows that contain a room you have
    // actually entered. They count rows of the padded frame, not of the
    // dungeon, so the number does not say how far the top edge is (#328).
    for (i = 0; i < DUNGEON_GRID_H; ++i) {
        u8 base = (u8)(i * DUNGEON_GRID_W);
        u8 n, show = 0;
        if (base >= size) break;
        for (n = 0; n < DUNGEON_GRID_W && (u8)(base + n) < size; ++n) {
            u8 cell = (u8)(base + n);
            if (cell == here || run_state_dungeon_cell_seen(cell)) show = 1;
        }
        if (show && (u8)(gy[base] + dy) <= MAP_VIEW_MAX_Y)
            map_put(19, (u8)(gy[base] + dy), (u8)(HUD_DIGIT_0 + map_frame_oy + i + 1));
    }
    // A corridor exists on the compass only after both rooms it joins have
    // been entered or charted. The goal marker does not leak the path.
    for (i = 0; i < size; ++i) {
        u8 a_seen = run_state_dungeon_cell_seen(i);
        for (j = (u8)(i + 1); j < size; ++j) {
            u8 b_seen = run_state_dungeon_cell_seen(j);
            u8 gate;
            u8 adjacent = (gy[i] == gy[j]
                    && (gx[i] + 3 == gx[j] || gx[j] + 3 == gx[i]))
                || (gx[i] == gx[j]
                    && (gy[i] + 3 == gy[j] || gy[j] + 3 == gy[i]));
            if (!a_seen || !b_seen) continue;
            // A corridor is drawn only with both of its rooms on screen.
            if ((u8)(gx[i] + dx) > MAP_VIEW_MAX_X
                || (u8)(gx[j] + dx) > MAP_VIEW_MAX_X
                || (u8)(gy[i] + dy) > MAP_VIEW_MAX_Y
                || (u8)(gy[j] + dy) > MAP_VIEW_MAX_Y) continue;
            if (!adjacent || !run_state_dungeon_cells_connected(i, j))
                continue;
            gate = law ? law_lock_edge_attr(i, j) : 0xFF;
            {
                u8 x0, y0, x1, y1, t, pal;
                u8 route_edge = ((i == here && j == route_next)
                    || (j == here && i == route_next));
                // Route edge glows cyan; a Law Lock corridor wears the
                // colour of the state that opens it; others stay plain.
                pal = route_edge ? BGPAL_CRYSTAL
                    : gate;
                if (gy[i] == gy[j]) {
                    x0 = x1 = (u8)((gx[i] < gx[j] ? gx[i] : gx[j]) + dx + 2);
                    y0 = (u8)(gy[i] + dy);
                    y1 = (u8)(y0 + 1);
                    t = BGT_MAP_PATH_H;
                } else {
                    x0 = (u8)(gx[i] + dx);
                    x1 = (u8)(x0 + 1);
                    y0 = y1 = (u8)((gy[i] < gy[j] ? gy[i] : gy[j]) + dy + 2);
                    t = BGT_MAP_PATH_V;
                }
                if (pal == 0xFF) {
                    map_put(x0, y0, t);
                    map_put(x1, y1, t);
                } else {
                    map_put_attr(x0, y0, t, pal);
                    map_put_attr(x1, y1, t, pal);
                }
            }
        }
    }
    // The rift-well link between local rooms 2 and 8 (map_marks.c).
    if (run_state.bosses_beaten > 0 && size > 8) map_draw_rift_link(here);
    map_draw_dungeon_legend();
    // "LAW" in the colour of the active state: corridors of the same colour
    // are open now, the others wait for an altar.
    if (law) law_lock_map_key();
    // Last, so no key paints over it: the edge ! for an off-screen goal.
    if (next_trial < size)
        map_goal_edge_mark((u8)(gx[next_trial] + dx),
            (u8)(gy[next_trial] + dy));
}

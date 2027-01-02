#pragma bank 76   /* coord lane, #2077: bank-map.txt (Dec 25) is stale; 63 is full */
// #2077: a combat-sealed room must say why its doors stay shut. A scrolling
// (31x31) room freezes every body outside the camera's padded view
// (entity_visibility_far.c), so a Flutterbat hanging in a far pocket never
// comes to the hero, and nothing on screen said the room still held it: a
// live playtest walked into a barred door with 17 hostiles left, most of them
// frozen out of sight, and read the level as having no route.
//
// Pushing into the barred door now shows the count left (FOES nn). If no
// hostile is in view, a few frozen bodies are roused: each moves into the
// view, onto floor the hero can walk to, on the side it hung on. Waking
// them where they hang would not help (the far ones stay frozen, and a bat
// only flutters); not counting them would let a room be left by walking past
// its pockets; waking every room when it seals would change every fight. This
// only acts when the hero is already trying to leave and sees nothing to hit.
#include <gb/gb.h>

#include "core/types.h"
#include "game/entity.h"
#include "game/player.h"
#include "game/puzzle_spawner.h"
#include "game/room.h"
#include "game/enemy_ai.h"
#include "game/enemy_grid.h"
#include "game/seal_rouse.h"
#include "render/hud.h"
#include "render/tiles.h"
#include "game/loop.h"
#include "content.h"

// room.c calls on every frame the hero pushes a barred door; act at the
// door thud's own cadence (room_hold_at_door's 20-frame door_bump_cd).
#define SEAL_BUMP_FRAMES 20
static u16 seal_bump_at;

// A roused body keeps this far (px, either axis) from the hero's top-left.
#define ROUSE_NEAR 32

// The body is frozen off camera, counts toward the seal, and runs only on
// camera: the complement of entity_update_nonprojectile's off-screen cases.
static u8 rousable(const entity_t *e) {
    if (e->type != ENT_ENEMY
        || (e->flags & (EF_ACTIVE | EF_ALIVE | EF_ON_SCREEN))
            != (EF_ACTIVE | EF_ALIVE))
        return 0;
    if (ENEMY_IS_CLEAR_HAZARD(e) || PUZZLE_SPAWNED(e)) return 0;
    switch (e->ai_data[0]) {
        // A (mini-)boss holds its own ground; self-ticking hiders come back
        // by their own timers.
        case ENEMY_STONE_SENTINEL:
        case ENEMY_SHADE:
        case ENEMY_VEIL_MAGUS:
        case ENEMY_VAULT_HAND:
            return 0;
    }
    return 1;
}

// A 16x16 body the hero could stand in: every tile under x+1..x+15,
// y..y+15 walkable. That covers room_player_position_clear's own open-ground
// scan (x+2..x+13, y..y+15) and the Flutterbat's corners, in one table scan
// (a wide room's positions fit a byte).
static u8 body_clear(u8 x, u8 y) {
    return enemy_grid_clear(x, (u8)(y - 1), 15, 16);
}

static u8 absdiff(u8 a, u8 b) { return a > b ? (u8)(a - b) : (u8)(b - a); }

// Landing spots: a grid of 16x16 cells over the view, aligned to the hero so
// the hero's own body is one cell (GRID_COLS x GRID_ROWS at most; the view's
// inset is 136 x 112 px). A cell is open when a body fits there, and reached
// when a chain of open cells joins it to the hero's 4 neighbours. Two
// side-by-side open cells cover every position between them, so the hero can
// walk from one to the next: every reached cell is reachable on foot.
// Byte arithmetic throughout: only a wide room (at most 248 px) gets here.
#define GRID_COLS 9
#define GRID_ROWS 8
// On the caller's stack for one push: WRAM is short (stack reserve).
typedef struct {
    u8 x0, y0;               // world px of cell (0, 0)
    u8 cols, rows;
    u16 reach[GRID_ROWS];    // bit c of row r: cell (c, r) is reached
} rouse_grid_t;

static void grid_build(rouse_grid_t *g) {
    u8 hx = (u8)player.x, hy = (u8)player.y;
    u8 x0 = (u8)(room_camera_x + 4), y0 = (u8)(room_camera_y + 4);
    u8 x1 = (u8)(room_camera_x + (ROOM_VIEW_W_PX - 20));
    u8 y1 = (u8)(room_camera_y + (ROOM_VIEW_H_PX - 20));
    u16 open[GRID_ROWS];
    u16 bit;
    i8 hc, hr;
    u8 r, c, k, cx, cy, more;
    // The first cell at or inside the inset on the hero's 16 px lattice.
    g->x0 = (u8)(x0 + ((u8)(hx - x0) & 15));
    g->y0 = (u8)(y0 + ((u8)(hy - y0) & 15));
    g->cols = (u8)(((u8)(x1 - g->x0) >> 4) + 1);
    g->rows = (u8)(((u8)(y1 - g->y0) >> 4) + 1);
    if (g->cols > GRID_COLS) g->cols = GRID_COLS;
    if (g->rows > GRID_ROWS) g->rows = GRID_ROWS;
    // The hero's cell: -1 just before the grid (a door threshold outside
    // the inset), where its neighbours still count.
    hc = hx < g->x0 ? -1 : (i8)((u8)(hx - g->x0) >> 4);
    hr = hy < g->y0 ? -1 : (i8)((u8)(hy - g->y0) >> 4);
    for (r = 0, cy = g->y0; r < g->rows; ++r, cy += 16) {
        open[r] = 0;
        g->reach[r] = 0;
        for (c = 0, cx = g->x0, bit = 1; c < g->cols; ++c, cx += 16, bit <<= 1)
            if (body_clear(cx, cy)) open[r] |= bit;
    }
    // Seeds: the open 4-neighbours of the hero's cell. Theirs touch the
    // hero's body, so no wall lies between (the hero may stand half in a
    // door's wall).
    for (k = 0; k < 4; ++k) {
        i8 nc = (i8)(hc + (k == 0 ? -1 : k == 1 ? 1 : 0));
        i8 nr = (i8)(hr + (k == 2 ? -1 : k == 3 ? 1 : 0));
        if (nc >= 0 && nc < (i8)g->cols && nr >= 0 && nr < (i8)g->rows)
            g->reach[(u8)nr] |= (u16)1 << (u8)nc;
    }
    for (r = 0; r < g->rows; ++r) g->reach[r] &= open[r];
    // Grow through open cells until nothing changes.
    do {
        more = 0;
        for (r = 0; r < g->rows; ++r) {
            u16 m = g->reach[r];
            m |= (u16)(m << 1) | (u16)(m >> 1);
            if (r) m |= g->reach[r - 1];
            if (r + 1 < g->rows) m |= g->reach[r + 1];
            m &= open[r];
            if (m != g->reach[r]) {
                g->reach[r] = m;
                more = 1;
            }
        }
    } while (more);
    // No landing on top of the hero: drop cells within ROUSE_NEAR.
    for (r = 0, cy = g->y0; r < g->rows; ++r, cy += 16) {
        if (absdiff(cy, hy) >= ROUSE_NEAR) continue;
        for (c = 0, cx = g->x0, bit = 1; c < g->cols; ++c, cx += 16, bit <<= 1)
            if (absdiff(cx, hx) < ROUSE_NEAR) g->reach[r] &= (u16)~bit;
    }
}

// Put e on the reached cell nearest where it hangs; the cell is then taken.
// The body's own movement rule must accept the spot too (a ground body
// refuses pits and live magma).
static u8 rouse_to_grid(rouse_grid_t *g, entity_t *e) {
    u8 ex = (u8)FIX8_TO_INT(e->x), ey = (u8)FIX8_TO_INT(e->y);
    fix8_t ox = e->x, oy = e->y;
    for (;;) {
        u8 r, c, cx, cy, br = 0, bx = 0, by = 0;
        u16 m, bbit = 0, best = 0xFFFF;
        for (r = 0, cy = g->y0; r < g->rows; ++r, cy += 16) {
            u8 dy;
            u16 bit;
            m = g->reach[r];
            if (!m) continue;
            dy = absdiff(cy, ey);
            for (c = 0, cx = g->x0, bit = 1; c < g->cols;
                 ++c, cx += 16, bit <<= 1) {
                u16 d;
                if (!(m & bit)) continue;
                d = (u16)dy + absdiff(cx, ex);
                if (d < best) {
                    best = d;
                    br = r;
                    bbit = bit;
                    bx = cx;
                    by = cy;
                }
            }
        }
        if (!bbit) return 0;
        g->reach[br] &= (u16)~bbit;
        e->x = FIX8(bx);
        e->y = FIX8(by);
        if (enemy_try_step(e, 0, 0)) return 1;
        e->x = ox;
        e->y = oy;
    }
}

static u8 hostile_in_view(void) {
    u8 i;
    for (i = 0; i < MAX_ENTITIES; ++i) {
        const entity_t *e = &entities[i];
        if (e->type == ENT_ENEMY
            && (e->flags & (EF_ACTIVE | EF_ALIVE | EF_ON_SCREEN))
                == (EF_ACTIVE | EF_ALIVE | EF_ON_SCREEN)
            && !ENEMY_IS_CLEAR_HAZARD(e))
            return 1;
    }
    return 0;
}

// FOES and the count: HUD red, two digits from 10 (the word card trims a
// trailing blank, so FOES 7 keeps its gap before the digit).
u8 hud_foes_fill(u8 word, u8 *row) BANKED {
    u8 n = (u8)(word - NW_FOES_BASE);
    row[0] = BGT_AREA_F;
    row[1] = BGT_AREA_O;
    row[2] = BGT_AREA_E;
    row[3] = HUD_STATUS_S;
    row[4] = n >= 10 ? (u8)(HUD_DIGIT_0 + n / 10) : HUD_BLANK;
    row[5] = (u8)(HUD_DIGIT_0 + n % 10);
    return 7;
}

void hud_show_foes(u8 n) BANKED {
    if (n > 0xFF - NW_FOES_BASE) n = 0xFF - NW_FOES_BASE;
    hud_notice_pair(HUD_NOTICE_WORD, (u8)(NW_FOES_BASE + n));
}

void seal_door_bump(u8 alive) BANKED {
    u8 i, roused = 0;
    rouse_grid_t grid;
    if ((u16)(loop_frame_counter - seal_bump_at) < SEAL_BUMP_FRAMES) return;
    seal_bump_at = loop_frame_counter;
    if ((room_world_width > ROOM_VIEW_W_PX
            || room_world_height > ROOM_VIEW_H_PX)
        && !hostile_in_view()) {
        grid_build(&grid);
        for (i = 0; i < MAX_ENTITIES && roused < SEAL_ROUSE_MAX; ++i) {
            entity_t *e = &entities[i];
            if (!rousable(e) || !rouse_to_grid(&grid, e)) continue;
            e->flags |= EF_ON_SCREEN;
            fx_spawn(SPR_FX_IMPACT, 2, FIX8_TO_INT(e->x), FIX8_TO_INT(e->y), 8);
            roused++;
        }
    }
    // The word queue drops a repeat of the card that is up or waiting and
    // replaces the A MAX hint, so each push at most queues a changed count.
    if (alive) hud_show_foes(alive);
}

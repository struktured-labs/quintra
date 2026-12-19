#pragma bank 41
// The Tidewell. See tide_room.h for the room's contract.
#include <gb/gb.h>
#include "audio/sfx.h"
#include "core/types.h"
#include "game/entity.h"
#include "game/pack_alpha.h"
#include "game/pickup.h"
#include "game/player.h"
#include "game/procgen.h"
#include "game/projectile.h"
#include "game/rime_room.h"
#include "game/room.h"
#include "game/run_state.h"
#include "game/status.h"
#include "game/tide_room.h"
#include "game/waygear.h"
#include "render/tiles.h"
#include "content.h"

extern u8 new_monsters_in_room;

#define T (TIDE_S)
// The last stand of a swimmer off the water (WRAM; see swim_step).
static i16 tide_safe_x, tide_safe_y;
#define PUSH_HOLD   10          // frames of contact before a shove (room.c)
#define DRIFT_EVERY 20          // frames per current step
#define WHEEL_EVERY 60          // a held wheel turns again after this
#define FIRE_EVERY  70          // frames between spout shots (alternating)

// TIDE-LAYOUT-BEGIN (parsed by scripts/test_tide_room.py)
// One char per 2x2 cell. 'E' entry (dais)  'D' dais  'T' terrace
// 'B' basin  'v' '^' '<' '>' basin with a current  'x' reed basin (no
// crate)  'P' weight plate (basin)  'R' Raise wheel (dais)  'L' Lower
// wheel (dais)  'g' moon gate  'G' goal (dais)  'J' Jagger roost (solid)
// 'j' Jagger bridge (terrace)  'k' Jagger ground (dais)  'c' crate on a
// terrace  '#' wall. The west wall is open beside 'E'.
static const char tide_layout[TIDE_CH][TIDE_CW + 1] = {
    "EDDDR",
    "TcTcT",
    "TTTTT",
    "#>>>v",
    "GgBBv",
    "##B#v",
    "#Jj#v",
    "#LkP<",
    "#xBTD",
};
// TIDE-LAYOUT-END

// Cells of note (must match the layout above).
#define R_CX 4
#define R_CY 0
#define L_CX 1
#define L_CY 7
#define P_CX 3
#define P_CY 7
#define GATE_CX 1
#define GATE_CY 4
#define GOAL_CX 0
#define GOAL_CY 4
#define ROOST_CX 1
#define ROOST_CY 6
#define BRIDGE_CX 2
#define BRIDGE_CY 6
#define GROUND_CX 2
#define GROUND_CY 7
// Spouts: one in the east wall firing west along row 7, one in the north
// wall firing south down column 2.
#define SPOUT_E_TY TIDE_TY(7)
#define SPOUT_N_TX TIDE_TX(2)

static const i8 dir_x[4] = { 0, 1, 0, -1 };
static const i8 dir_y[4] = { -1, 0, 1, 0 };

#define PXC(cx) ((i16)TIDE_TX(cx) << 3)
#define PYC(cy) ((i16)TIDE_TY(cy) << 3)

static char cell_at(u8 cx, u8 cy) {
    if (cx >= TIDE_CW || cy >= TIDE_CH) return '#';
    return tide_layout[cy][cx];
}

// Tide at which a cell is under water; 9 never.
static u8 tier(char c) {
    if (c == 'T' || c == 'j' || c == 'c') return 2;
    if (c == 'B' || c == 'P' || c == 'x' || c == 'v' || c == '^'
        || c == '<' || c == '>') return 1;
    return 9;
}

static u8 flooded(u8 cx, u8 cy) {
    return tier(cell_at(cx, cy)) <= T->tide ? 1 : 0;
}

static u8 crate_at(u8 cx, u8 cy) {
    u8 i;
    for (i = 0; i < TIDE_CRATES; ++i)
        if (T->cx[i] == cx && T->cy[i] == cy) return (u8)(i + 1);
    return 0;
}

static u8 gate_open(void) {
    return (T->tide == 0 && crate_at(P_CX, P_CY)) ? 1 : 0;
}

static void wset(u8 x, u8 y, u8 t) {
    if (y < ROOM_H) {
        if (x < ROOM_W) room_tilemap[y][x] = t;
        else room_world_extension[y][(u8)(x - ROOM_W)] = t;
    } else room_world_bottom[(u8)(y - ROOM_H)][x] = t;
}

static u8 tile_attr(u8 t) {
    if (t == BGT_WILD_WATER) return BGPAL_CRYSTAL;
    if (t == BGT_WALL || t == BGT_PILLAR || (t >= BGT_BLOCK && t <= BGT_BLOCK_BR))
        return BGPAL_WALL;
    if (t == BGT_SWITCH || t == BGT_SWITCH_PRESSED) return BGPAL_DOOR;
    return BGPAL_FLOOR;
}

// The tile a cell shows now. 0 means a resting crate (a BLOCK quad).
static u8 cell_tile(u8 cx, u8 cy) {
    char c = cell_at(cx, cy);
    u8 wet = flooded(cx, cy);
    if (crate_at(cx, cy)) return wet ? BGT_PATH : 0;
    if (wet) return BGT_WILD_WATER;
    switch (c) {
    case '#': return BGT_WALL;
    case 'J': return BGT_PILLAR;
    case 'g': return gate_open() ? BGT_FLOOR : BGT_PILLAR;
    case 'R': return T->tide == 2 ? BGT_SWITCH_PRESSED : BGT_SWITCH;
    case 'L': return T->tide == 0 ? BGT_SWITCH_PRESSED : BGT_SWITCH;
    case 'P': return BGT_SWITCH;
    case 'G': return (run_state.dungeon_puzzles & RUN_RIME_SOLVED_BIT)
        ? BGT_SWITCH_PRESSED : BGT_SWITCH;
    case 'x': return BGT_GRASS;
    case 'T': case 'j': case 'c': return BGT_FLOOR2;
    case 'B': case 'v': case '^': case '<': case '>': return BGT_FLOOR3;
    }
    return BGT_FLOOR;
}

// World arrays now (collision sees the change this frame); VRAM later.
static void cell_write(u8 cx, u8 cy) {
    u8 x = TIDE_TX(cx), y = TIDE_TY(cy), t = cell_tile(cx, cy);
    u8 i = (u8)(cy * TIDE_CW + cx);
    // Only a cell whose look changed is queued for VRAM.
    if (room_tile_at_px((i16)x << 3, (i16)y << 3) == (t ? t : BGT_BLOCK))
        return;
    if (t) {
        wset(x, y, t); wset((u8)(x + 1), y, t);
        wset(x, (u8)(y + 1), t); wset((u8)(x + 1), (u8)(y + 1), t);
    } else {
        wset(x, y, BGT_BLOCK); wset((u8)(x + 1), y, BGT_BLOCK_TR);
        wset(x, (u8)(y + 1), BGT_BLOCK_BL);
        wset((u8)(x + 1), (u8)(y + 1), BGT_BLOCK_BR);
    }
    T->dirty[i >> 3] |= (u8)(1 << (i & 7));
}

static void write_all(void) {
    u8 cx, cy;
    for (cy = 0; cy < TIDE_CH; ++cy)
        for (cx = 0; cx < TIDE_CW; ++cx) cell_write(cx, cy);
}

// Up to three changed cells per vblank, read back from the world arrays
// before the wait so the vblank only copies.
static void paint_step(void) {
    u8 i, n = 0, k, any = 0;
    u8 tt[3][4], aa[3][4], mx[3], my[3];
    for (i = 0; i < 6; ++i) any |= T->dirty[i];
    if (!any) return;
    for (i = 0; i < TIDE_CW * TIDE_CH && n < 3; ++i) {
        u8 x, y;
        if (!(T->dirty[i >> 3] & (u8)(1 << (i & 7)))) continue;
        T->dirty[i >> 3] &= (u8)~(1 << (i & 7));
        x = TIDE_TX(i % TIDE_CW);
        y = TIDE_TY(i / TIDE_CW);
        for (k = 0; k < 4; ++k) {
            tt[n][k] = room_tile_at_px((i16)((u8)(x + (k & 1))) << 3,
                (i16)((u8)(y + (k >> 1))) << 3);
            aa[n][k] = tile_attr(tt[n][k]);
        }
        mx[n] = ROOM_BG_MAP_X(x);
        my[n] = ROOM_BG_MAP_Y(y);
        n++;
    }
    wait_vbl_done();
    for (i = 0; i < n; ++i) {
        VBK_REG = 0;
        set_bkg_tiles(mx[i], my[i], 2, 2, tt[i]);
        VBK_REG = 1;
        set_bkg_tiles(mx[i], my[i], 2, 2, aa[i]);
    }
    VBK_REG = 0;
}

// The hero's body box (x+2..x+13, y+8..y+15) against a cell.
static u8 body_on(u8 cx, u8 cy) {
    i16 x0 = player.x + 2, y0 = player.y + 8;
    i16 bx = PXC(cx), by = PYC(cy);
    if (x0 + 12 <= bx || x0 >= bx + 16) return 0;
    if (y0 + 8 <= by || y0 >= by + 16) return 0;
    return 1;
}

// Any live enemy whose centre sits in the cell.
static u8 enemy_on(u8 cx, u8 cy) {
    u8 i;
    i16 bx = PXC(cx), by = PYC(cy);
    for (i = 0; i < MAX_ENTITIES; ++i) {
        entity_t *e = &entities[i];
        if (!(e->flags & EF_ACTIVE) || e->type != ENT_ENEMY) continue;
        if (e->x + 8 >= bx && e->x + 8 < bx + 16
            && e->y + 8 >= by && e->y + 8 < by + 16) return 1;
    }
    return 0;
}

static u8 foot_on(u8 cx, u8 cy) {
    u8 fx = (u8)((player.x + 8) >> 3), fy = (u8)((player.y + 12) >> 3);
    return ((u8)(fx - TIDE_TX(cx)) < 2 && (u8)(fy - TIDE_TY(cy)) < 2) ? 1 : 0;
}

// A player shot whose centre crosses the Raise wheel turns it.
static u8 shot_on(u8 cx, u8 cy) {
    u8 i;
    i16 bx = PXC(cx), by = PYC(cy);
    for (i = 0; i < MAX_ENTITIES; ++i) {
        entity_t *e = &entities[i];
        i16 x, y;
        if ((e->flags & (EF_ACTIVE | EF_PLAYER_PROJ))
            != (EF_ACTIVE | EF_PLAYER_PROJ) || e->type != ENT_PROJECTILE)
            continue;
        x = e->x + 4; y = e->y + 4;
        if (x < bx || x >= bx + 16 || y < by || y >= by + 16) continue;
        entity_kill(i);
        return 1;
    }
    return 0;
}

static void refuse(void) {
    T->refusals++;
    T->cool = 20;
    sfx_play(SFX_REFUSE);
}

// Monsters swept off a cell that turned to water or to a resting crate
// wait in the courtyard west of the doorway, spread over four tiles.
static void sweep_enemies(void) {
    u8 i, cx, cy, t;
    for (i = 0; i < MAX_ENTITIES; ++i) {
        entity_t *e = &entities[i];
        i16 ex, ey;
        if (!(e->flags & EF_ACTIVE) || e->type != ENT_ENEMY) continue;
        ex = e->x + 8 - ((i16)TIDE_TX(0) << 3);
        ey = e->y + 8 - ((i16)TIDE_TY(0) << 3);
        if (ex < 0 || ey < 0) continue;
        cx = (u8)(ex >> 4);
        cy = (u8)(ey >> 4);
        if (cx >= TIDE_CW || cy >= TIDE_CH) continue;
        t = cell_tile(cx, cy);
        if (t && t != BGT_WILD_WATER && t != BGT_WALL && t != BGT_PILLAR)
            continue;
        e->x = (i16)((u8)(12 + (i & 3)) << 3);
        e->y = (i16)((u8)(TIDE_TY(0)) << 3);
    }
}

// The water never rises on a dry hero, and a raft never sets down under one.
static u8 tide_set(u8 to) {
    u8 cx, cy, from = T->tide;
    for (cy = 0; cy < TIDE_CH; ++cy)
        for (cx = 0; cx < TIDE_CW; ++cx) {
            u8 tr = tier(cell_at(cx, cy));
            if (!body_on(cx, cy)) continue;
            if (to > from && tr > from && tr <= to && !crate_at(cx, cy))
                return 0;
            if (to < from && tr <= from && tr > to && crate_at(cx, cy))
                return 0;
            if (cell_at(cx, cy) == 'g' && to) return 0;
        }
    T->tide = to;
    write_all();
    sweep_enemies();
    T->moves++;
    T->drift_t = DRIFT_EVERY;
    sfx_play(to > from ? SFX_DOOR : SFX_PORTAL);
    room_shake(1, 8);
    return 1;
}

static void raise(void) {
    if (T->tide >= 2 || !tide_set((u8)(T->tide + 1))) refuse();
}

static void lower(void) {
    if (!T->tide || !tide_set((u8)(T->tide - 1))) refuse();
}

static u8 no_crate(char c) {
    return (c == '#' || c == 'R' || c == 'L' || c == 'E' || c == 'G'
        || c == 'k' || c == 'j' || c == 'J' || c == 'g' || c == 'x') ? 1 : 0;
}

// Floating crates ride their current one cell; never under or onto the hero.
static void drift_step(void) {
    u8 i, nx, ny, d;
    char c;
    for (i = 0; i < TIDE_CRATES; ++i) {
        u8 cx = T->cx[i], cy = T->cy[i];
        if (!flooded(cx, cy)) continue;
        c = cell_at(cx, cy);
        if (c == '^') d = 0;
        else if (c == '>') d = 1;
        else if (c == 'v') d = 2;
        else if (c == '<') d = 3;
        else continue;
        nx = (u8)(cx + dir_x[d]);
        ny = (u8)(cy + dir_y[d]);
        if (!flooded(nx, ny) || no_crate(cell_at(nx, ny)) || crate_at(nx, ny)
            || body_on(cx, cy) || body_on(nx, ny) || enemy_on(nx, ny)) continue;
        T->cx[i] = nx;
        T->cy[i] = ny;
        cell_write(cx, cy);
        cell_write(nx, ny);
        if (cell_at(nx, ny) == 'P') cell_write(GATE_CX, GATE_CY);
        sfx_play(SFX_TICK);
    }
}

// ---- the shove (resting crates only; a floating one is a raft) ----

static u8 resting_crate_px(i16 px, i16 py, u8 *which) {
    u8 i;
    i16 lx, ly;
    for (i = 0; i < TIDE_CRATES; ++i) {
        if (flooded(T->cx[i], T->cy[i])) continue;
        lx = px - PXC(T->cx[i]);
        ly = py - PYC(T->cy[i]);
        if (lx >= 0 && lx < 16 && ly >= 0 && ly < 16) { *which = i; return 1; }
    }
    return 0;
}

// The d-pad direction pressing into a crate, by room.c's leading-edge
// probes (1 px past the collision box, both cross-axis corners). 0xFF none.
static u8 contact(u8 *which) {
    u8 k = joypad() & (J_UP | J_DOWN | J_LEFT | J_RIGHT);
    i16 x = player.x, y = player.y;
    if (k == J_LEFT && (resting_crate_px(x + 1, y + 9, which)
            || resting_crate_px(x + 1, y + 14, which))) return 3;
    if (k == J_RIGHT && (resting_crate_px(x + 14, y + 9, which)
            || resting_crate_px(x + 14, y + 14, which))) return 1;
    if (k == J_UP && (resting_crate_px(x + 3, y - 1, which)
            || resting_crate_px(x + 12, y - 1, which))) return 0;
    if (k == J_DOWN && (resting_crate_px(x + 3, y + 16, which)
            || resting_crate_px(x + 12, y + 16, which))) return 2;
    return 0xFF;
}

static void push_step(void) {
    u8 which = 0, d, cx, cy, nx, ny;
    d = contact(&which);
    if (d == 0xFF) {
        if (T->push_t > 2) T->push_t -= 2;
        else { T->push_t = 0; T->push_dir = 0xFF; }
        return;
    }
    if (d != T->push_dir) { T->push_dir = d; T->push_t = 0; }
    if (++T->push_t < PUSH_HOLD) return;
    T->push_t = 0;
    T->push_dir = 0xFF;
    cx = T->cx[which];
    cy = T->cy[which];
    nx = (u8)(cx + dir_x[d]);
    ny = (u8)(cy + dir_y[d]);
    if (no_crate(cell_at(nx, ny)) || crate_at(nx, ny) || enemy_on(nx, ny)
        || body_on(nx, ny)) {
        if (!T->cool) refuse();
        return;
    }
    T->cx[which] = nx;
    T->cy[which] = ny;
    cell_write(cx, cy);
    cell_write(nx, ny);
    // The plate decides the gate, on and off.
    if ((cx == P_CX && cy == P_CY) || (nx == P_CX && ny == P_CY))
        cell_write(GATE_CX, GATE_CY);
    T->moves++;
    T->drift_t = DRIFT_EVERY;
    sfx_play(SFX_TICK);
}

// ---- the Jagger ----

// It stands on its ground below high tide and on its roost at high tide,
// walking by the bridge cell between them.
static void jagger_step(void) {
    u8 tx, ty, wx, wy;
    if (T->tide == 2) { tx = (u8)PXC(ROOST_CX); ty = (u8)PYC(ROOST_CY); }
    else { tx = (u8)PXC(GROUND_CX); ty = (u8)PYC(GROUND_CY); }
    wx = (u8)PXC(BRIDGE_CX);
    wy = (u8)PYC(BRIDGE_CY);
    if (rime_jx == tx && rime_jy == ty) { rime_jagger_hold = 1; return; }
    rime_jagger_hold = 0;
    if (T->tide == 2) {
        // Ground -> bridge (north), then bridge -> roost (west).
        if (rime_jy != wy && rime_jx == wx) rime_jy--;
        else if (rime_jx > tx) rime_jx--;
        else if (rime_jx < tx) rime_jx++;
        else if (rime_jy != ty) rime_jy = (u8)(rime_jy < ty ? rime_jy + 1 : rime_jy - 1);
    } else {
        // Roost -> bridge (east), then bridge -> ground (south).
        if (rime_jx != wx && rime_jy == wy) rime_jx++;
        else if (rime_jy < ty) rime_jy++;
        else if (rime_jy > ty) rime_jy--;
        else if (rime_jx != tx) rime_jx = (u8)(rime_jx < tx ? rime_jx + 1 : rime_jx - 1);
    }
}

static void jagger_home(void) {
    rime_jx = (u8)PXC(GROUND_CX);
    rime_jy = (u8)PYC(GROUND_CY);
    rime_jagger_hold = 1;
}

// ---- spouts ----

static void spout_step(void) {
    u8 actor;
    if (--T->fire_t) return;
    T->fire_t = FIRE_EVERY;
    actor = status_enemy_actor;
    status_enemy_actor = 0xFF;      // not any enemy's shot: no status quirks
    if (T->fire_n ^= 1)
        projectile_spawn_enemy((i16)((u8)(TIDE_X0 + 2 * TIDE_CW) << 3) - 8,
            ((i16)SPOUT_E_TY << 3) + 4, -1, 0, 1);
    else
        projectile_spawn_enemy(((i16)SPOUT_N_TX << 3) + 4,
            (i16)TIDE_TY(0) << 3, 0, 1, 1);
    status_enemy_actor = actor;
    sfx_play(SFX_FIRE);
}

// ---- swimmers ----

// A Picsean or a Tide Raft owner may walk on water everywhere else. Here
// the water turns them back to their last dry stand, as it does everyone,
// so the rafts and the crate logistics stay the puzzle.
static void swim_step(void) {
    u8 t = room_tile_at_px(player.x + 8, player.y + 12);
    if (t != BGT_WILD_WATER || !WAYGEAR_TILE_PASSABLE(BGT_WILD_WATER)) {
        tide_safe_x = player.x;
        tide_safe_y = player.y;
        return;
    }
    player.x = tide_safe_x;
    player.y = tide_safe_y;
    if (!T->cool) refuse();
}

// ---- state ----

static void restore(void) {
    u8 i, cx, cy, n = 0;
    T->tide = 0;
    for (cy = 0; cy < TIDE_CH; ++cy)
        for (cx = 0; cx < TIDE_CW; ++cx)
            if (cell_at(cx, cy) == 'c' && n < TIDE_CRATES) {
                T->cx[n] = cx;
                T->cy[n] = cy;
                n++;
            }
    for (i = 0; i < 6; ++i) T->dirty[i] = 0;
    T->push_dir = 0xFF;
    T->push_t = 0;
    T->drift_t = DRIFT_EVERY;
    T->wheel_t = 0;
    T->cool = 20;
    T->fire_t = FIRE_EVERY;
    jagger_home();
    write_all();
}

static u8 dirty_state(void) {
    return (T->tide || T->cx[0] != 1 || T->cy[0] != 1
        || T->cx[1] != 3 || T->cy[1] != 1) ? 1 : 0;
}

// Footprint, apron, and the corridor west to the central trail (x11).
static u8 in_zone(u8 ex, u8 ey) {
    if (ex >= (u8)(TIDE_X0 - 4) && ey >= TIDE_Y0) return 1;
    return (ex >= 11 && ey >= (u8)(TIDE_TY(0) - 1)
        && ey <= (u8)(TIDE_TY(0) + 2)) ? 1 : 0;
}

u8 tide_prepare(void) BANKED {
    u8 i, x, y, lost_alpha = 0;
    if (!procgen_current_room_is_large || room_world_width < ROOM_WIDE_W_PX
        || room_world_height < ROOM_WIDE_H_PX) return 0;
    // Decline (ordinary room) if something that must persist sits in the
    // footprint or its apron. Loose coins / hearts / MP are swept.
    for (i = 0; i < MAX_ENTITIES; ++i) {
        entity_t *e = &entities[i];
        if (!(e->flags & EF_ACTIVE) || e->type != ENT_PICKUP) continue;
        if (in_zone((u8)((e->x + 8) >> 3), (u8)((e->y + 8) >> 3))
            && e->ai_data[0] != PICKUP_HEART_HALF
            && e->ai_data[0] != PICKUP_COIN_1
            && e->ai_data[0] != PICKUP_COIN_5
            && e->ai_data[0] != PICKUP_MP) return 0;
    }
    for (i = 0; i < MAX_ENTITIES; ++i) {
        entity_t *e = &entities[i];
        u8 id;
        if (!(e->flags & EF_ACTIVE)) continue;
        id = e->ai_data[0];
        // Basilisks own the Jagger's bank-1 OBJ tiles; never mix them in.
        if (e->type == ENT_ENEMY && (id == ENEMY_LEYBEAM
                || id == ENEMY_SUN_BASILISK || id == ENEMY_NOX_BASILISK)) {
            if (e->flags & EF_ALPHA) lost_alpha = 1;
            entity_kill(i);
            continue;
        }
        if (!in_zone((u8)((e->x + 8) >> 3), (u8)((e->y + 8) >> 3))) continue;
        if (e->type == ENT_PICKUP) { entity_kill(i); continue; }
        // Monsters stay in the room: they wait in the courtyard instead.
        if (e->type == ENT_ENEMY) {
            e->x = (i16)((u8)(12 + (i & 3)) << 3);
            e->y = (i16)((u8)(TIDE_Y0 - 3 + ((i >> 2) & 1)) << 3);
        }
    }
    if (lost_alpha) enemy_pack_promote_heir();
    // Walls: the whole box, then the cells, then the doorway and spouts.
    for (y = TIDE_Y0; y < (u8)(TIDE_Y0 + 2 + 2 * TIDE_CH); ++y)
        for (x = TIDE_X0; x < (u8)(TIDE_X0 + 2 + 2 * TIDE_CW); ++x)
            wset(x, y, BGT_WALL);
    wset(TIDE_X0, TIDE_TY(0), BGT_FLOOR);
    wset(TIDE_X0, (u8)(TIDE_TY(0) + 1), BGT_FLOOR);
    wset((u8)(TIDE_X0 + 1 + 2 * TIDE_CW), SPOUT_E_TY, BGT_PILLAR);
    wset(SPOUT_N_TX, TIDE_Y0, BGT_PILLAR);
    // Always-open apron west of the doorway, then a two-tile corridor on
    // the doorway rows back to the central trail.
    for (y = (u8)(TIDE_TY(0) - 1); y <= (u8)(TIDE_TY(0) + 2); ++y)
        for (x = (u8)(TIDE_X0 - 4); x < TIDE_X0; ++x)
            wset(x, y, BGT_FLOOR);
    for (y = TIDE_TY(0); y <= (u8)(TIDE_TY(0) + 1); ++y)
        for (x = 11; x < (u8)(TIDE_X0 - 4); ++x)
            wset(x, y, BGT_FLOOR);
    restore();
    for (i = 0; i < 6; ++i) T->dirty[i] = 0;   // room_draw paints it all
    T->on_r = T->on_l = T->inside = 0;
    T->resets = T->refusals = T->moves = 0;
    T->fire_n = 0;
    rime_charge = 0;
    room_freeze_beats = 0;
    tide_safe_x = player.x;
    tide_safe_y = player.y;
    rime_live = 8;
    new_monsters_in_room = 1;
    return 1;
}

void tide_reset(void) BANKED {
    restore();
    // Puzzle state only: HP, MP and run-long Pack charges are untouched.
    player.x = (i16)((u8)(TIDE_X0 - 3) << 3);
    player.y = (i16)(((u8)TIDE_TY(0) << 3) - 4);
    if (player.iframes < 45) player.iframes = 45;
    T->on_r = T->on_l = 0;
    T->inside = 0;
    tide_safe_x = player.x;
    tide_safe_y = player.y;
    T->resets++;
    sfx_play(SFX_PORTAL);
    room_shake(1, 10);
}

static void solve(void) {
    run_state.dungeon_puzzles |= RUN_RIME_SOLVED_BIT;
    cell_write(GOAL_CX, GOAL_CY);
    sfx_play(SFX_PUZZLE);
    room_shake(1, 18);
    // Same reward as a mandatory puzzle: one physical Pack tool charge.
    // #1264: a puzzle's reward stays until the hero leaves the room.
    pickup_mark_persistent(pickup_spawn_item((u8)(22 + ((u8)run_state.run_seed + rime_cell) % 3),
        player.x, player.y));
}

void tide_tick(void) BANKED {
    u8 fx, fy, inside, on, in_lane;
    new_monsters_in_room = 1;
    // The Jagger here is a guard, never a statue.
    if (room_freeze_beats) room_freeze_beats = 0;
    if (T->cool) T->cool--;
    paint_step();

    fx = (u8)((player.x + 8) >> 3);
    fy = (u8)((player.y + 12) >> 3);
    inside = (fx >= TIDE_X0 && fx < (u8)(TIDE_X0 + 2 + 2 * TIDE_CW)
        && fy >= TIDE_Y0 && fy < (u8)(TIDE_Y0 + 2 + 2 * TIDE_CH)) ? 1 : 0;
    // Walking out restores the entry state (the solved goal stays).
    if (T->inside && !inside && dirty_state()) {
        restore();
        T->resets++;
    }
    T->inside = inside;

    jagger_step();
    in_lane = (body_on(ROOST_CX, ROOST_CY) || body_on(BRIDGE_CX, BRIDGE_CY)
        || body_on(GROUND_CX, GROUND_CY)) ? 1 : 0;
    rime_jagger_hazards(in_lane);

    if (!inside) return;
    swim_step();
    spout_step();

    // Wheels: a step turns one, a held wheel turns again every second, and
    // a shot turns the Raise wheel from anywhere in line with it.
    on = foot_on(R_CX, R_CY);
    if (on && !T->on_r) { raise(); T->wheel_t = WHEEL_EVERY; }
    else if (on && !--T->wheel_t) {
        T->wheel_t = WHEEL_EVERY;
        if (T->tide < 2) raise();
    } else if (!T->cool && shot_on(R_CX, R_CY)) {
        raise();
        T->cool = 20;
    }
    T->on_r = on;
    on = foot_on(L_CX, L_CY);
    if (on && !T->on_l) { lower(); T->wheel_t = WHEEL_EVERY; }
    else if (on && !--T->wheel_t) {
        T->wheel_t = WHEEL_EVERY;
        if (T->tide) lower();
    }
    T->on_l = on;

    push_step();
    if (!--T->drift_t) {
        T->drift_t = DRIFT_EVERY;
        drift_step();
    }

    if (foot_on(GOAL_CX, GOAL_CY)
        && !(run_state.dungeon_puzzles & RUN_RIME_SOLVED_BIT)) solve();
}

#pragma bank 38
// The Mire Ferry (#996). See ferry_room.h and
// docs/superpowers/specs/2026-12-12-mire-ferry-addendum.md.
//
// Ported from #155 (M4 Lockmire Ferry) onto main's pocket hooks. One layout
// and one painter turn puzzle state into tiles, as in the Ember Crucible.
// Nothing here reads or writes run_state.dungeon_puzzles: every payout is
// once per room build, and all state is WRAM rebuilt on entry.

#include <gb/gb.h>

#include "audio/sfx.h"
#include "core/types.h"
#include "game/entity.h"
#include "game/ferry_room.h"
#include "game/keyhall_room.h"
#include "game/ford_room.h"
#include "game/pack_alpha.h"
#include "game/pickup.h"
#include "game/player.h"
#include "game/procgen.h"
#include "game/rime_room.h"
#include "game/tone_room.h"
#include "game/room.h"
#include "game/run_state.h"
#include "render/hud.h"
#include "render/tiles.h"
#include "content.h"

extern u8 new_monsters_in_room;
extern u8 room_has_speakers;

u8 ferry_held, ferry_ped, ferry_open, ferry_paid;
u8 ferry_dir;
u8 ferry_gate, ferry_wpress;
u8 ferry_lure;
u8 ferry_lx, ferry_ly;
u8 ferry_jst;
u8 ferry_refusals;
u8 ferry_hints;
static u8 ferry_frame;
static u8 ferry_hinted;         // the drop zone said START for this carry
static u8 ferry_cool;           // flip plate re-arm frames
static u8 ferry_edge;           // standing-on latches, below
static u8 ferry_touch;          // doors touched last frame
static u8 ferry_dirty;          // something left its entry state
static i16 ferry_safe_x, ferry_safe_y;

#define EDGE_RESET  1
#define EDGE_FLIP   2
#define EDGE_PED    4
#define EDGE_GOAL   8
#define EDGE_INSIDE 16

#define WX(lx) FERRY_WX(lx)
#define WY(ly) FERRY_WY(ly)
#define PX(lx) ((u8)(WX(lx) << 3))
#define PY(ly) ((u8)(WY(ly) << 3))

// FERRY-LAYOUT-BEGIN (mirrored by scripts/test_ferry_room.py)
// '#' wall  '.' floor  's' Star door  'h' Heart door  'g' gate  '=' window
// 'W' weight plate  'e' lane belt  'p' fixed west belt  'J' Jagger rest
// 'G' vault goal  'r' reset plate  'f' flip plate (BG switches, #1003)
static const char ferry_layout[FERRY_H][FERRY_W + 1] = {
    "############",
    "#..........#",   // pedestals: Heart (2,1), Star (5,1), lure (8,1)
    "#..........#",
    "#..........#",
    "#rr........#",   // reset plate (1..2, 4..5)
    "#rr........#",
    "...........#",   // entrance rows 6..7
    "...........#",
    "#####ss#####",   // Star door
    "#.....ff.###",   // ferry hall; flip plate (6..7, 9..10)
    "#.....ff.###",
    "#WWeeeeeeJJ#",   // weight plate | east belt | Jagger rest
    "#WWeeeeeeJJ#",
    "#........pp#",   // fixed west-belt preview
    "#==##gg##==#",   // windows | gate
    "#..h....h..#",   // closet | Heart door W | ante | Heart door E | vault
    "#..h....hGG#",
    "############",
};
// FERRY-LAYOUT-END

static void wset(u8 x, u8 y, u8 t) {
    if (y < ROOM_H) {
        if (x < ROOM_W) room_tilemap[y][x] = t;
        else room_world_extension[y][(u8)(x - ROOM_W)] = t;
    } else room_world_bottom[(u8)(y - ROOM_H)][x] = t;
}

static u8 want(u8 lx, u8 ly) {
    switch (ferry_layout[ly][lx]) {
        case '.': case 'J': return BGT_FLOOR;
        case 'e': case 'p': return BGT_FLOOR2;
        case '=': return BGT_DOOR_LOCKED;
        case 's': return (ferry_open & FERRY_DOOR_STAR)
            ? BGT_FLOOR : BGT_DOOR_LOCKED;
        case 'h': return (ferry_open & ((lx == FERRY_HEART_W_X)
                ? FERRY_DOOR_HEART_W : FERRY_DOOR_HEART_E))
            ? BGT_FLOOR : BGT_DOOR_LOCKED;
        case 'g': return ferry_gate ? BGT_FLOOR : BGT_DOOR_LOCKED;
        case 'W': return ferry_wpress ? BGT_SWITCH_PRESSED : BGT_SWITCH;
        case 'r': return BGT_SWITCH;
        case 'f': return ferry_dir ? BGT_SWITCH_PRESSED : BGT_SWITCH;
        case 'G': return (ferry_paid & FERRY_PAID_VAULT)
            ? BGT_SWITCH_PRESSED : BGT_SWITCH;
    }
    return BGT_WALL;
}

// Same attributes the room renderer gives these tiles (tiles_area.c), so a
// live repaint and a BG reload agree.
static u8 attr_of(u8 t, u8 x, u8 y) {
    if (t == BGT_FLOOR2) return FERRY_BELT_ATTR(x, y);
    if (t == BGT_DOOR_LOCKED) return BGPAL_CRACK;
    if (t == BGT_SWITCH || t == BGT_SWITCH_PRESSED) return BGPAL_DOOR;
    if (t == BGT_WALL) return BGPAL_WALL;
    return BGPAL_FLOOR;
}

u8 ferry_attr_at(u8 x, u8 y, u8 tile) BANKED {
    // Keywright Hall (rime_live 9): the hall's own colours, from WRAM.
    if (rime_live == 9) return KEYHALL_ATTR_AT(x, y, tile);
    // The Frost Ford (#994, rime_live 5) shares this call: its fords are
    // the cracked floor east of its west wall, in the crystal ramp.
    if (rime_live == 5)
        return (tile == BGT_FLOOR2 && x >= (u8)(FORD_X0 - 1))
            ? BGPAL_CRYSTAL : 0xFF;
    // The Tone Path's socket (#1013, rime_live 7) is gold floor.
    if (rime_live == 7) return TONE_SOCKET_ATTR(x, y, tile);
    if (tile != BGT_FLOOR2 || x < FERRY_X0 || x >= (u8)(FERRY_X0 + FERRY_W)
        || y < WY(FERRY_LANE_Y) || y > WY(FERRY_PREVIEW_Y)) return 0xFF;
    return FERRY_BELT_ATTR(x, y);
}

// World arrays first, all at once, so collision and the rules see the new
// state this frame. Then VRAM, one vblank per row that changed (live), or
// the lane rows when only the belt direction (an attribute) changed.
static void paint(u8 live, u8 force_lane) {
    u8 x, y, t[FERRY_W], a[FERRY_W];
    u32 rows = 0;
    for (y = 0; y < FERRY_H; ++y)
        for (x = 0; x < FERRY_W; ++x) {
            u8 w = want(x, y);
            if (room_tile_at_px((i16)(WX(x) << 3), (i16)(WY(y) << 3)) == w)
                continue;
            wset(WX(x), WY(y), w);
            rows |= (u32)1 << y;
        }
    if (!live) return;
    if (force_lane) rows |= (u32)3 << FERRY_LANE_Y;
    for (y = 0; y < FERRY_H; ++y) {
        if (!(rows & ((u32)1 << y))) continue;
        for (x = 0; x < FERRY_W; ++x) {
            t[x] = want(x, y);
            a[x] = attr_of(t[x], WX(x), WY(y));
        }
        wait_vbl_done();
        VBK_REG = 0;
        set_bkg_tiles(ROOM_BG_MAP_X(WX(0)), ROOM_BG_MAP_Y(WY(y)), FERRY_W, 1, t);
        VBK_REG = 1;
        set_bkg_tiles(ROOM_BG_MAP_X(WX(0)), ROOM_BG_MAP_Y(WY(y)), FERRY_W, 1, a);
        VBK_REG = 0;
    }
}

// Entry state of every moving part. The payouts (ferry_paid) never return.
static void restore(void) {
    ferry_held = 0;
    ferry_ped = FERRY_HEART | FERRY_STAR;
    ferry_open = 0;
    ferry_dir = 0;
    ferry_gate = 0;
    ferry_wpress = 0;
    ferry_lure = 0;
    rime_charge = 0;
    ferry_hinted = 0;
    ferry_jst = FERRY_J_IDLE;
    rime_jx = PX(FERRY_REST_X);
    rime_jy = PY(FERRY_LANE_Y);
    ferry_cool = 20;
    ferry_touch = 0x07;
    ferry_dirty = 0;
    // Standing on a plate or pedestal after a reset does not re-trigger it.
    ferry_edge = (u8)(ferry_edge | EDGE_RESET | EDGE_FLIP | EDGE_PED | EDGE_GOAL);
}

// Footprint + apron + the corridor west to the central N-S trail (x11).
static u8 in_zone(u8 ex, u8 ey) {
    if (ex >= (u8)(FERRY_X0 - 4) && ey >= FERRY_Y0
        && ey < (u8)(FERRY_Y0 + FERRY_H)) return 1;
    return (ex >= 11 && ey >= (u8)(WY(FERRY_ENTRY_Y) - 1)
        && ey <= (u8)(WY(FERRY_ENTRY_Y) + 2)) ? 1 : 0;
}

u8 ferry_prepare(void) BANKED {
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
        // Basilisks own the bank-1 OBJ tiles the Jagger uses.
        if (e->type == ENT_ENEMY && (id == ENEMY_LEYBEAM
                || id == ENEMY_SUN_BASILISK || id == ENEMY_NOX_BASILISK)) {
            if (e->flags & EF_ALPHA) lost_alpha = 1;
            entity_kill(i);
            continue;
        }
        if (e->type != ENT_ENEMY && e->type != ENT_PICKUP) continue;
        if (in_zone((u8)((e->x + 8) >> 3), (u8)((e->y + 8) >> 3))) {
            if (e->type == ENT_ENEMY && (e->flags & EF_ALPHA)) lost_alpha = 1;
            entity_kill(i);
        }
    }
    if (lost_alpha) enemy_pack_promote_heir();
    // The ferry guide stands inside the entry hall, under the lure's
    // pedestal and clear of the pedestals, reset plate and entrance rows.
    // A talks: how to carry and drop the lure, and why.
    pickup_spawn_wayfarer(WAYFARER_FERRY_GUIDE,
        FIX8((i16)PX(FERRY_GUIDE_X)), FIX8((i16)PY(FERRY_GUIDE_Y)));
    room_has_speakers = 1;
    ferry_paid = 0;
    ferry_refusals = 0;
    ferry_hints = 0;
    ferry_edge = 0;
    restore();
    paint(0, 0);
    // Always-open apron west of the entrance, then a two-tile corridor on
    // the entrance rows back to the central trail.
    for (y = (u8)(FERRY_ENTRY_Y - 1); y <= (u8)(FERRY_ENTRY_Y + 2); ++y)
        for (x = (u8)(FERRY_X0 - 4); x < FERRY_X0; ++x)
            wset(x, WY(y), BGT_FLOOR);
    for (y = FERRY_ENTRY_Y; y <= (u8)(FERRY_ENTRY_Y + 1); ++y)
        for (x = 11; x < (u8)(FERRY_X0 - 4); ++x)
            wset(x, WY(y), BGT_FLOOR);
    ferry_edge = 0;
    ferry_touch = 0;
    ferry_frame = 0;
    ferry_safe_x = player.x;
    ferry_safe_y = player.y;
    rime_jagger_hold = 0;
    rime_resets = 0;
    rime_live = 3;
    new_monsters_in_room = 1;
    return 1;
}

void ferry_reset(void) BANKED {
    // Warp first, then relock: the hero is never sealed behind a door.
    player.x = (i16)PX(3);
    player.y = (i16)PY(FERRY_ENTRY_Y - 1);
    if (player.iframes < 45) player.iframes = 45;
    ferry_safe_x = player.x;
    ferry_safe_y = player.y;
    restore();
    paint(1, 1);
    rime_jagger_hold = 30;
    rime_resets++;
    sfx_play(SFX_PORTAL);
    room_shake(1, 10);
}

static void refuse(void) {
    ferry_refusals++;
    sfx_play(SFX_REFUSE);
}

// Hero feet centre on a 2x2 block at local (lx, ly).
static u8 foot_on(u8 lx, u8 ly) {
    u8 fx = (u8)((player.x + 8) >> 3), fy = (u8)((player.y + 12) >> 3);
    return ((u8)(fx - WX(lx)) < 2 && (u8)(fy - WY(ly)) < 2) ? 1 : 0;
}

// Feet boxes: x+2..x+13, y+8..y+15 (hero and Jagger alike).
static u8 feet_overlap(i16 ax, i16 ay, i16 bx, i16 by) {
    return (ax + 2 <= bx + 13 && bx + 2 <= ax + 13
        && ay + 8 <= by + 15 && by + 8 <= ay + 15) ? 1 : 0;
}

// The Jagger is fenced to its lane row: it only ever moves along x, over
// the lane, its rest and the weight plate, and never into the hero.
static u8 jagger_fits(i16 nx) {
    u8 t0 = room_tile_at_px(nx + 2, (i16)rime_jy + 8);
    u8 t1 = room_tile_at_px(nx + 13, (i16)rime_jy + 8);
    if (nx < (i16)PX(FERRY_W_X) || nx > (i16)PX(FERRY_REST_X)) return 0;
    if (t0 == BGT_WALL || t1 == BGT_WALL) return 0;
    return feet_overlap(nx, (i16)rime_jy, player.x, player.y) ? 0 : 1;
}

static u8 hero_fits(i16 nx, i16 ny) {
    u8 k;
    static const u8 cx[3] = { 2, 8, 13 };
    for (k = 0; k < 3; ++k) {
        if (!room_tile_walkable(room_tile_at_px(nx + cx[k], ny + 8))) return 0;
        if (!room_tile_walkable(room_tile_at_px(nx + cx[k], ny + 15))) return 0;
    }
    return feet_overlap(nx, ny, (i16)rime_jx, (i16)rime_jy) ? 0 : 1;
}

// Belt push under a feet centre: +2 east, -2 west, 0 none.
static i8 belt_at(i16 x, i16 y) {
    u8 tx = (u8)((x + 8) >> 3), ty = (u8)((y + 12) >> 3);
    if (room_tile_at_px((i16)(tx << 3), (i16)(ty << 3)) != BGT_FLOOR2) return 0;
    if (ty == WY(FERRY_PREVIEW_Y)) return -2;
    if (ty < WY(FERRY_LANE_Y) || ty > WY(FERRY_LANE_Y + 1)) return 0;
    return ferry_dir ? -2 : 2;
}

// Past the Star door (rows 9..16): carrying the lure in there repeats the
// START cue. The drop itself works anywhere in the pocket.
static u8 in_cue_zone(void) {
    u8 ty = (u8)((player.y + 12) >> 3);
    return (ty >= WY(FERRY_CUE_Y0) && ty < WY(FERRY_H - 1)) ? 1 : 0;
}

// START is the cue: the lure is a Pack TOOL, not a B item, so a player who
// only tries A and B never finds it. Word cards, existing art only.
static void hint_start(void) {
    ferry_hints++;
    hud_show_word(NW_START);
}

// The lure goes down at the hero's feet, anywhere in the pocket: where to
// stand was the confusing part, and the Jagger heads for the weight plate
// once woken wherever the lure lies (jagger_step). Carrying it out of the
// pocket resets the room, so a carried lure is always inside.
void ferry_drop_lure(void) BANKED {
    if (rime_live != 3 || ferry_lure != 1) {
        refuse();
        return;
    }
    ferry_lure = 2;
    rime_charge = 0;
    ferry_lx = (u8)(((player.x + 8) >> 3) << 3);
    ferry_ly = (u8)(((player.y + 12) >> 3) << 3);
    ferry_dirty = 1;
    if (ferry_jst == FERRY_J_IDLE) ferry_jst = FERRY_J_SEEK;
    sfx_play(SFX_DOOR);
}

static void jagger_step(void) {
    i8 b;
    if (rime_jagger_hold) { rime_jagger_hold--; return; }
    if (ferry_jst == FERRY_J_SETTLED) return;
    if ((u8)((u8)(rime_jx + 8) >> 3) <= WX(FERRY_W_X + 1)) {
        // Feet on the weight plate: it settles there until a reset.
        rime_jx = PX(FERRY_W_X);
        ferry_jst = FERRY_J_SETTLED;
        sfx_play(SFX_TICK);
        return;
    }
    b = belt_at((i16)rime_jx, (i16)rime_jy);
    if (b) {
        // On the belt it rides, with no walking of its own.
        if (jagger_fits((i16)rime_jx + b)) rime_jx = (u8)(rime_jx + b);
        else if (jagger_fits((i16)rime_jx + (b > 0 ? 1 : -1)))
            rime_jx = (u8)(rime_jx + (b > 0 ? 1 : -1));
        return;
    }
    // Off the belt, a woken Jagger walks west, toward the weight plate, at
    // half speed. Every drop spot counts the same: the belt decides.
    if (ferry_jst != FERRY_J_SEEK || (ferry_frame & 1)) return;
    if (jagger_fits((i16)rime_jx - 1)) rime_jx--;
}

// The hero is pushed 1 px a frame, half the Jagger's ride: crossing the
// lane drifts about two tiles, so a climb from the ante never lands on the
// flip plate by accident.
static void hero_belt(void) {
    i8 b = belt_at(player.x, player.y);
    if (!b) return;
    b = (b > 0) ? 1 : -1;
    if (hero_fits(player.x + b, player.y)) player.x += b;
}

static void pickups_step(void) {
    static const u8 ped_x[2] = { FERRY_PED_HEART_X, FERRY_PED_STAR_X };
    u8 k, on = 0, bit;
    for (k = 0; k < 2; ++k) {
        bit = (u8)(1 << k);
        if (!(ferry_ped & bit) || !foot_on(ped_x[k], FERRY_PED_Y)) continue;
        on = 1;
        if (ferry_edge & EDGE_PED) break;
        if (ferry_held & bit) refuse();     // one of each type at a time
        else {
            ferry_held |= bit;
            ferry_ped &= (u8)~bit;
            ferry_dirty = 1;
            sfx_play_cue(SFX_CUE_STEP);
        }
        break;
    }
    if (ferry_lure == 0 && foot_on(FERRY_PED_LURE_X, FERRY_PED_Y)) {
        on = 1;
        if (!(ferry_edge & EDGE_PED)) {
            ferry_lure = 1;
            rime_charge = 1;
            ferry_dirty = 1;
            ferry_hinted = 0;
            sfx_play_cue(SFX_CUE_STEP);
            // LURE, then START: the same pair a new B item shows.
            hud_show_word(NW_LURE);
            hint_start();
        }
    }
    ferry_edge = on ? (u8)(ferry_edge | EDGE_PED) : (u8)(ferry_edge & ~EDGE_PED);
}

static void doors_step(void) {
    static const u8 dx[3] = { FERRY_STAR_X, FERRY_HEART_W_X, FERRY_HEART_E_X };
    static const u8 dy[3] = { FERRY_STAR_Y, FERRY_HEART_Y, FERRY_HEART_Y };
    static const u8 dw[3] = { 16, 8, 8 };
    static const u8 dh[3] = { 8, 16, 16 };
    static const u8 dkey[3] = { FERRY_STAR, FERRY_HEART, FERRY_HEART };
    u8 d, bit, touch = 0;
    i16 fx0 = player.x + 1, fx1 = player.x + 14;
    i16 fy0 = player.y + 7, fy1 = player.y + 16;
    for (d = 0; d < 3; ++d) {
        i16 x0 = (i16)PX(dx[d]), y0 = (i16)PY(dy[d]);
        bit = (u8)(1 << d);
        if (ferry_open & bit) continue;
        if (fx1 < x0 || fx0 >= x0 + (i16)dw[d]
            || fy1 < y0 || fy0 >= y0 + (i16)dh[d]) continue;
        touch |= bit;
        if (ferry_touch & bit) continue;
        if (!(ferry_held & dkey[d])) { refuse(); continue; }
        // A matching key is spent on a real unlock, never on a bump.
        ferry_held &= (u8)~dkey[d];
        ferry_open |= bit;
        ferry_dirty = 1;
        paint(1, 0);
        sfx_play(SFX_DOOR);
        if (bit == FERRY_DOOR_HEART_W && !(ferry_paid & FERRY_PAID_COIN)) {
            ferry_paid |= FERRY_PAID_COIN;
            pickup_spawn(PICKUP_COIN_5, FIX8((i16)PX(FERRY_COIN_X)),
                FIX8((i16)PY(FERRY_COIN_Y)));
        }
    }
    ferry_touch = touch;
}

static void gate_step(void) {
    u8 want_open = (ferry_jst == FERRY_J_SETTLED
        || foot_on(FERRY_W_X, FERRY_LANE_Y)) ? 1 : 0;
    u8 dirty = 0;
    if (want_open != ferry_wpress) { ferry_wpress = want_open; dirty = 1; }
    if (want_open != ferry_gate) {
        // Never close the bars on the hero.
        if (want_open || player.x + 13 < (i16)PX(FERRY_GATE_X)
            || player.x + 2 >= (i16)PX(FERRY_GATE_X + 2)
            || player.y + 15 < (i16)PY(FERRY_GATE_Y)
            || player.y + 8 >= (i16)PY(FERRY_GATE_Y + 1)) {
            ferry_gate = want_open;
            dirty = 1;
            sfx_play(want_open ? SFX_DOOR : SFX_TICK);
        }
    }
    if (dirty) paint(1, 0);
}

static void evict_and_absorb(void) {
    u8 i, hit = 0;
    for (i = 0; i < MAX_ENTITIES; ++i) {
        entity_t *e = &entities[i];
        i16 cx, cy;
        if (!(e->flags & EF_ACTIVE)) continue;
        if (e->type == ENT_ENEMY) {
            if (ferry_frame & 7) continue;
            cx = e->x + 8; cy = e->y + 8;
            if (cx < (i16)((FERRY_X0 - 1) * 8) || cy < (i16)(FERRY_Y0 * 8)
                || cy >= (i16)((FERRY_Y0 + FERRY_H) * 8)) continue;
            e->x = (i16)PX(-4);
            e->y = (i16)PY(FERRY_ENTRY_Y);
        } else if (e->type == ENT_PROJECTILE && (e->flags & EF_PLAYER_PROJ)) {
            // The Jagger eats shots: it is not an entity and has no HP.
            u8 w = (u8)(e->hitbox >> 4), h = (u8)(e->hitbox & 0x0F);
            if (e->x + w <= (i16)rime_jx + 1 || e->x >= (i16)rime_jx + 15
                || e->y + h <= (i16)rime_jy + 1 || e->y >= (i16)rime_jy + 16)
                continue;
            entity_kill(i);
            hit = 1;
        }
    }
    if (hit) sfx_play(SFX_TICK);
}

static void solve(void) {
    ferry_paid |= FERRY_PAID_VAULT;
    paint(1, 0);
    player.hp = player.hp_max;
    player.mp = player.mp_max;
    hud_redraw_hp();
    hud_redraw_mp();
    sfx_play(SFX_PUZZLE);
    room_shake(1, 18);
}

void ferry_tick(void) BANKED {
    u8 fx, fy, inside, on;
    new_monsters_in_room = 1;
    ferry_frame++;
    if (ferry_cool) ferry_cool--;

    fx = (u8)((player.x + 8) >> 3);
    fy = (u8)((player.y + 12) >> 3);
    inside = (fx >= FERRY_X0 && fx < (u8)(FERRY_X0 + FERRY_W)
        && fy >= FERRY_Y0 && fy < (u8)(FERRY_Y0 + FERRY_H)) ? 1 : 0;
    // Walking out of the entrance is the same reset, without the warp.
    if ((ferry_edge & EDGE_INSIDE) && !inside && ferry_dirty) {
        restore();
        paint(1, 1);
    }
    ferry_edge = inside ? (u8)(ferry_edge | EDGE_INSIDE)
        : (u8)(ferry_edge & ~EDGE_INSIDE);

    on = foot_on(FERRY_RESET_X, FERRY_RESET_Y);
    if (on && !(ferry_edge & EDGE_RESET)) {
        ferry_edge |= EDGE_RESET;
        ferry_reset();
        return;
    }
    if (!on) ferry_edge &= (u8)~EDGE_RESET;

    if (inside) hero_belt();
    if (feet_overlap(player.x, player.y, (i16)rime_jx, (i16)rime_jy)) {
        // The Jagger's touch is a shove back, never damage.
        player.x = ferry_safe_x;
        player.y = ferry_safe_y;
    } else {
        ferry_safe_x = player.x;
        ferry_safe_y = player.y;
    }

    pickups_step();
    // Carrying the lure past the Star door repeats the START cue, once per
    // carry.
    if (ferry_lure == 1 && !ferry_hinted && in_cue_zone()) {
        ferry_hinted = 1;
        hint_start();
    }
    on = foot_on(FERRY_FLIP_X, FERRY_FLIP_Y);
    if (!on) ferry_edge &= (u8)~EDGE_FLIP;
    else if (!(ferry_edge & EDGE_FLIP) && !ferry_cool) {
        // Belt tiles are walkable either way, so a flip under a body is safe.
        ferry_edge |= EDGE_FLIP;
        ferry_dir ^= 1;
        ferry_dirty = 1;
        ferry_cool = 20;
        paint(1, 1);
        sfx_play(SFX_DOOR);
    }
    doors_step();
    jagger_step();
    gate_step();

    on = (foot_on(FERRY_GOAL_X, FERRY_GOAL_Y) && fy == WY(FERRY_GOAL_Y)) ? 1 : 0;
    if (on && !(ferry_edge & EDGE_GOAL) && !(ferry_paid & FERRY_PAID_VAULT))
        solve();
    ferry_edge = on ? (u8)(ferry_edge | EDGE_GOAL) : (u8)(ferry_edge & ~EDGE_GOAL);
    evict_and_absorb();
}

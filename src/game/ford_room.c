#pragma bank 39
// The Frost Ford (#994). See ford_room.h for the room's contract. Banks
// 1-31 are full, so this file is pinned to cold bank 38.
#include <gb/gb.h>
#include "audio/sfx.h"
#include "core/types.h"
#include "game/dungeon_director.h"
#include "game/entity.h"
#include "game/ford_room.h"
#include "game/pack_alpha.h"
#include "game/pickup.h"
#include "game/player.h"
#include "game/procgen.h"
#include "game/rime_room.h"
#include "game/room.h"
#include "game/run_state.h"
#include "render/rime_art.h"
#include "render/text.h"
#include "render/tiles.h"
#include <gbdk/console.h>
#include "content.h"

extern u8 new_monsters_in_room;

u8 ford_a, ford_b;
u8 ford_resets;
u8 ford_blink;
u8 ford_offcam_cues;
u8 ford_refusals;
static u8 ford_queue;           // regions still to paint (one per frame)
static u8 ford_flash;           // region currently blinking (bit)
static u8 ford_flash_t;
static u8 ford_cool;            // debounce after any press
static u8 ford_cue;             // off-camera cue already played this press
static u8 on_a, on_a2, on_b, on_reset;
static u8 ford_frame;

#define WX(lx) ((u8)(FORD_X0 + (lx)))
#define WY(ly) ((u8)(FORD_Y0 + (ly)))
#define PX(lx) ((u8)(WX(lx) << 3))
#define PY(ly) ((u8)(WY(ly) << 3))

// FORD-LAYOUT-BEGIN (mirrored by scripts/test_ford_room.py)
// '#' wall  '.' floor  'A' Switch A (gold plate, 2x2)  'G' goal plate
// 'R' preview cairn  'W' preview ford  'C' chasm bed  'F' sill bed
// 'B' Switch B (lit while B is on)  'S' entrance reset plate. All plates
// are BG switch tiles: bank-1 OBJ 188-191 belong to the bomb blast (#1003).
static const char ford_layout[FORD_H][FORD_W + 1] = {
    "############",
    "#..SS.##.BB#",   // reset plate (3,1); Switch B (9,1)
    "#..SS.##.BB#",
    "#.....##...#",
    "#AA...FF...#",   // Switch A (1,4); sill bed F1 (6..7, 4..5)
    "#AA...FF...#",
    "......##.AA#",   // entrance rows 6..7; twin Switch A (9,6)
    "......##.AA#",
    "#RR.WW##...#",   // previews: cairn (1,8), ford (4,8)
    "#RR.WW##...#",
    "#########CC#",   // chasm bed C1 (9..10, 10..11): alcove to hall
    "#########CC#",
    "#..........#",   // hall
    "#..........#",
    "#####CC#####",   // chasm bed C2 (5..6, 14..15): hall to vault
    "#####CC#####",
    "#..........#",   // vault
    "#...GG.....#",
    "#..........#",
    "############",
};
// FORD-LAYOUT-END

static const u8 reg_x[FORD_REGIONS] = { 6, 9, 5 };
static const u8 reg_y[FORD_REGIONS] = { 4, 10, 14 };
static const u8 reg_bed[FORD_REGIONS] = { BGT_FLOOR3, BGT_VOID, BGT_VOID };

static void wset(u8 x, u8 y, u8 t) {
    if (y < ROOM_H) {
        if (x < ROOM_W) room_tilemap[y][x] = t;
        else room_world_extension[y][(u8)(x - ROOM_W)] = t;
    } else room_world_bottom[(u8)(y - ROOM_H)][x] = t;
}

// One meaning per ramp: walk on the floor and crystal ones, not the wall.
static u8 tile_attr(u8 t) {
    if (t == BGT_FLOOR2) return BGPAL_CRYSTAL;      // ford
    if (t == BGT_PILLAR || t == BGT_VOID) return BGPAL_WALL;
    if (t == BGT_SWITCH || t == BGT_SWITCH_PRESSED) return BGPAL_DOOR;
    return BGPAL_FLOOR;
}

static u8 region_tile(u8 r) {
    if (ford_a && !ford_b) return BGT_PILLAR;
    return ford_a ? BGT_FLOOR2 : reg_bed[r];
}

static u8 plate_tile(void) {
    return ford_a ? BGT_SWITCH_PRESSED : BGT_SWITCH;
}

// Write one 2x2 block to the world arrays and, live, to the BG map.
static void block_put(u8 x, u8 y, u8 t, u8 attr, u8 live) {
    u8 tt[4], aa[4], i;
    wset(x, y, t); wset((u8)(x + 1), y, t);
    wset(x, (u8)(y + 1), t); wset((u8)(x + 1), (u8)(y + 1), t);
    if (!live) return;
    for (i = 0; i < 4; ++i) { tt[i] = t; aa[i] = attr; }
    wait_vbl_done();
    VBK_REG = 0;
    set_bkg_tiles(ROOM_BG_MAP_X(x), ROOM_BG_MAP_Y(y), 2, 2, tt);
    VBK_REG = 1;
    set_bkg_tiles(ROOM_BG_MAP_X(x), ROOM_BG_MAP_Y(y), 2, 2, aa);
    VBK_REG = 0;
}

static void region_paint(u8 r, u8 flash) {
    u8 t = region_tile(r);
    block_put(WX(reg_x[r]), WY(reg_y[r]), t,
        flash ? BGPAL_DOOR : tile_attr(t), 1);
}

static void plates_paint(u8 live) {
    u8 t = plate_tile();
    block_put(WX(FORD_A_X), WY(FORD_A_Y), t, BGPAL_DOOR, live);
    block_put(WX(FORD_A2_X), WY(FORD_A2_Y), t, BGPAL_DOOR, live);
    block_put(WX(FORD_B_X), WY(FORD_B_Y),
        ford_b ? BGT_SWITCH_PRESSED : BGT_SWITCH, BGPAL_DOOR, live);
}

static u8 region_in_view(u8 r) {
    u8 cx = (u8)(room_camera_x >> 3), cy = (u8)(room_camera_y >> 3);
    u8 x = WX(reg_x[r]), y = WY(reg_y[r]);
    // 20x18 tiles on screen; the bottom HUD row hides one more.
    return ((u8)(x + 2) > cx && x < (u8)(cx + 20)
        && (u8)(y + 2) > cy && y < (u8)(cy + 17)) ? 1 : 0;
}

// The hero's body box (x+2..x+13, y+8..y+15) against a 16x16 block.
static u8 body_on(u8 bx, u8 by) {
    i16 x0 = (i16)player.x + 2, y0 = (i16)player.y + 8;
    if (x0 + 12 <= (i16)bx || x0 >= (i16)bx + 16) return 0;
    if (y0 + 8 <= (i16)by || y0 >= (i16)by + 16) return 0;
    return 1;
}

static u8 hero_in_any_region(void) {
    u8 r;
    for (r = 0; r < FORD_REGIONS; ++r)
        if (body_on(PX(reg_x[r]), PY(reg_y[r]))) return 1;
    return 0;
}

static u8 foot_on(u8 lx, u8 ly) {
    u8 fx = (u8)((player.x + 8) >> 3), fy = (u8)((player.y + 12) >> 3);
    return ((u8)(fx - WX(lx)) < 2 && (u8)(fy - WY(ly)) < 2) ? 1 : 0;
}

// A player shot whose centre crosses a plate presses it (and is spent).
static u8 shot_on(u8 lx, u8 ly) {
    u8 i, bx = PX(lx), by = PY(ly);
    for (i = 0; i < MAX_ENTITIES; ++i) {
        entity_t *e = &entities[i];
        i16 cx, cy;
        if ((e->flags & (EF_ACTIVE | EF_PLAYER_PROJ))
            != (EF_ACTIVE | EF_PLAYER_PROJ) || e->type != ENT_PROJECTILE)
            continue;
        cx = e->x + 4; cy = e->y + 4;
        if (cx < (i16)bx || cx >= (i16)bx + 16) continue;
        if (cy < (i16)by || cy >= (i16)by + 16) continue;
        entity_kill(i);
        return 1;
    }
    return 0;
}

static void refuse(void) {
    ford_refusals++;
    sfx_play(SFX_REFUSE);
    ford_cool = 20;
}

static void commit(void) {
    ford_queue = (1 << FORD_REGIONS) - 1;
    ford_cue = 0;
    ford_cool = 20;
    plates_paint(1);
    sfx_play(SFX_DOOR);
}

static void press_a(void) {
    // A only moves rock: fords must turn back to cairns (B) first.
    if (ford_b) { refuse(); return; }
    // Rock never rises on the hero.
    if (!ford_a && hero_in_any_region()) { refuse(); return; }
    ford_a ^= 1;
    commit();
}

static void press_b(void) {
    if (!ford_a) { refuse(); return; }          // dud: no rock to turn
    if (ford_b && hero_in_any_region()) { refuse(); return; }
    ford_b ^= 1;
    commit();
}

static void evict_enemies(void) {
    u8 i;
    for (i = 0; i < MAX_ENTITIES; ++i) {
        entity_t *e = &entities[i];
        if (!(e->flags & EF_ACTIVE) || e->type != ENT_ENEMY) continue;
        if (e->x + 8 < (i16)FORD_KEEP_X0 || e->y + 8 < (i16)FORD_KEEP_Y0)
            continue;
        e->x = (i16)PX(-4);
        e->y = (i16)PY(FORD_ENTRY_Y);
    }
}

// Footprint + apron + the corridor west to the central trail (x11).
static u8 in_zone(u8 ex, u8 ey) {
    if (ex >= (u8)(FORD_X0 - 4) && ey >= FORD_Y0) return 1;
    return (ex >= 11 && ey >= (u8)(WY(FORD_ENTRY_Y) - 1)
        && ey <= (u8)(WY(FORD_ENTRY_Y) + 2)) ? 1 : 0;
}

static void restore(void) {
    u8 r;
    ford_a = ford_b = 0;
    ford_queue = ford_blink = ford_flash = ford_flash_t = 0;
    ford_cool = 20;
    for (r = 0; r < FORD_REGIONS; ++r)
        block_put(WX(reg_x[r]), WY(reg_y[r]), reg_bed[r], 0, 0);
    plates_paint(0);
}

u8 ford_prepare(void) BANKED {
    u8 i, x, y, t, lost_alpha = 0;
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
        // Basilisks own the Rime plate's bank-1 OBJ tiles; never mix them in.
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
    // The crystal ramp marks a ford by tile and column alone
    // (FORD_ATTR_AT), so no other cracked floor may stand in that strip.
    for (y = 0; y < (u8)(room_world_height >> 3); ++y)
        for (x = (u8)(FORD_X0 - 1); x < (u8)(room_world_width >> 3); ++x)
            if (room_tile_at_px((i16)x << 3, (i16)y << 3) == BGT_FLOOR2)
                wset(x, y, BGT_FLOOR);
    for (y = 0; y < FORD_H; ++y)
        for (x = 0; x < FORD_W; ++x) {
            char c = ford_layout[y][x];
            t = BGT_FLOOR;
            if (c == '#') t = BGT_WALL;
            else if (c == 'R') t = BGT_PILLAR;
            else if (c == 'W') t = BGT_FLOOR2;
            else if (c == 'S' || c == 'B') t = BGT_SWITCH;
            else if (c == 'G') t = (run_state.dungeon_puzzles
                & RUN_RIME_SOLVED_BIT) ? BGT_SWITCH_PRESSED : BGT_SWITCH;
            wset(WX(x), WY(y), t);
        }
    restore();
    // Always-open apron west of the entrance, then a two-tile corridor on
    // the entrance rows back to the central trail.
    for (y = (u8)(FORD_ENTRY_Y - 1); y <= (u8)(FORD_ENTRY_Y + 2); ++y)
        for (x = (u8)(FORD_X0 - 4); x < FORD_X0; ++x)
            wset(x, WY(y), BGT_FLOOR);
    for (y = FORD_ENTRY_Y; y <= (u8)(FORD_ENTRY_Y + 1); ++y)
        for (x = 11; x < (u8)(FORD_X0 - 4); ++x)
            wset(x, WY(y), BGT_FLOOR);
    on_a = on_a2 = on_b = on_reset = 0;
    ford_resets = ford_offcam_cues = ford_refusals = 0;
    rime_charge = 0;
    room_freeze_beats = 0;
    rime_live = 5;
    new_monsters_in_room = 1;
    return 1;
}

void ford_reset(void) BANKED {
    u8 r;
    restore();
    for (r = 0; r < FORD_REGIONS; ++r) region_paint(r, 0);
    plates_paint(1);
    // Puzzle state only: HP, MP and run-long Pack charges are untouched.
    player.x = (i16)PX(1);
    player.y = (i16)PY(FORD_ENTRY_Y - 1);
    if (player.iframes < 45) player.iframes = 45;
    on_reset = on_a = on_a2 = on_b = 1;
    ford_resets++;
    sfx_play(SFX_PORTAL);
    room_shake(1, 10);
}

static void solve(void) {
    u8 t[2] = { BGT_SWITCH_PRESSED, BGT_SWITCH_PRESSED };
    u8 a[2] = { BGPAL_DOOR, BGPAL_DOOR };
    run_state.dungeon_puzzles |= RUN_RIME_SOLVED_BIT;
    wset(WX(FORD_GOAL_X), WY(FORD_GOAL_Y), BGT_SWITCH_PRESSED);
    wset(WX(FORD_GOAL_X + 1), WY(FORD_GOAL_Y), BGT_SWITCH_PRESSED);
    wait_vbl_done();
    set_bkg_tiles(ROOM_BG_MAP_X(WX(FORD_GOAL_X)),
        ROOM_BG_MAP_Y(WY(FORD_GOAL_Y)), 2, 1, t);
    VBK_REG = 1;
    set_bkg_tiles(ROOM_BG_MAP_X(WX(FORD_GOAL_X)),
        ROOM_BG_MAP_Y(WY(FORD_GOAL_Y)), 2, 1, a);
    VBK_REG = 0;
    sfx_play(SFX_PUZZLE);
    room_shake(1, 18);
    // Same reward as a mandatory puzzle: one physical Pack tool charge.
    // #1264: a puzzle's reward stays until the hero leaves the room.
    pickup_mark_persistent(pickup_spawn_item((u8)(22 + ((u8)run_state.run_seed + rime_cell) % 3),
        player.x, player.y));
}

// One 2x2 region per frame. Off camera: one distinct cue per press, then a
// blink when that region scrolls into view.
static void paint_step(void) {
    u8 r;
    for (r = 0; r < FORD_REGIONS; ++r) {
        if (!(ford_queue & (1 << r))) continue;
        ford_queue &= (u8)~(1 << r);
        if (ford_flash & (1 << r)) ford_flash = ford_flash_t = 0;
        if (!region_in_view(r)) {
            ford_blink |= (u8)(1 << r);
            if (!ford_cue) {
                ford_cue = 1;
                ford_offcam_cues++;
                sfx_play(SFX_DISTRICT);
            }
        } else ford_blink &= (u8)~(1 << r);
        region_paint(r, 0);
        return;
    }
}

static void blink_step(void) {
    u8 r;
    if (ford_flash_t) {
        if (--ford_flash_t == 0) {
            for (r = 0; r < FORD_REGIONS; ++r)
                if (ford_flash & (1 << r)) region_paint(r, 0);
            ford_flash = 0;
        }
        return;
    }
    for (r = 0; r < FORD_REGIONS; ++r) {
        if (!(ford_blink & (1 << r)) || !region_in_view(r)) continue;
        ford_blink &= (u8)~(1 << r);
        ford_flash = (u8)(1 << r);
        ford_flash_t = 16;
        region_paint(r, 1);
        return;
    }
}

void ford_tick(void) BANKED {
    u8 on, ok;
    new_monsters_in_room = 1;
    if (ford_cool) ford_cool--;
    paint_step();
    blink_step();

    on = foot_on(FORD_RESET_X, FORD_RESET_Y);
    if (on && !on_reset) { ford_reset(); return; }
    on_reset = on;

    // Edges are sampled every frame; the cooldown and the paint queue only
    // gate the press, so a plate never fires late or swallows a fresh step.
    ok = (!ford_cool && !ford_queue) ? 1 : 0;
    on = foot_on(FORD_A_X, FORD_A_Y);
    if (ok && ((on && !on_a) || shot_on(FORD_A_X, FORD_A_Y))) {
        press_a();
        ok = 0;
    }
    on_a = on;
    on = foot_on(FORD_A2_X, FORD_A2_Y);
    if (ok && ((on && !on_a2) || shot_on(FORD_A2_X, FORD_A2_Y))) {
        press_a();
        ok = 0;
    }
    on_a2 = on;
    on = foot_on(FORD_B_X, FORD_B_Y);
    if (ok && ((on && !on_b) || shot_on(FORD_B_X, FORD_B_Y))) press_b();
    on_b = on;

    if (foot_on(FORD_GOAL_X, FORD_GOAL_Y)
        && !(run_state.dungeon_puzzles & RUN_RIME_SOLVED_BIT)) solve();

    if (!(++ford_frame & 7)) evict_enemies();
}

// Pack TOOL row entries for every pocket (declared in rime_room.h), drawn
// and confirmed here so the hot Pack bank only pays two far calls. They
// live in this bank because the Rime bank (then 30) was full (#994). Returns 2 to close the Pack and apply on resume.
void rime_pack_draw(u8 pipes) BANKED {
    gotoxy(3, 15);
    if (pipes) {
        text_write(rime_live == 3 ? "TOOL LURE x" : "TOOL PIPES x");
        text_u16(rime_charge);
    } else text_write("TOOL RESET ROOM");
    set_sprite_tile(8, pipes ? RIME_TILE_PIP : RIME_TILE_GLYPH);
    set_sprite_prop(8, pipes ? (3 | 0x08) : (5 | 0x08));
    move_sprite(8, 16, 135);
}

u8 rime_pack_a(u8 pipes) BANKED {
    if (pipes && !rime_charge) {
        sfx_play(SFX_HURT);
        return 1;
    }
    sfx_play(SFX_CLEAR);
    return 2;
}

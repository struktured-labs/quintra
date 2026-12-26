#pragma bank 39
// The Kite Kennel (#995). See kite_room.h for the room's contract. Banks
// 1-31 are full, so this file is pinned to cold bank 39.
#include <gb/gb.h>
#include "audio/sfx.h"
#include "core/types.h"
#include "game/dungeon_director.h"
#include "game/entity.h"
#include "render/hud.h"
#include "game/kite_room.h"
#include "game/law_lock.h"
#include "game/pack_alpha.h"
#include "game/pickup.h"
#include "game/player.h"
#include "game/procgen.h"
#include "game/rime_room.h"
#include "game/room.h"
#include "game/run_state.h"
#include "render/rime_art.h"
#include "render/tiles.h"
#include "content.h"

extern u8 new_monsters_in_room;

u8 kite_cell = 0xFF;
#define kite_cool  (SCRATCH_KITE[7])     // debounce after any press
#define on_l       (SCRATCH_KITE[8])     // standing-on latches
#define on_s       (SCRATCH_KITE[9])
#define on_reset   (SCRATCH_KITE[10])
#define kite_frame (SCRATCH_KITE[11])

#define WX(lx) ((u8)(KITE_X0 + (lx)))
#define WY(ly) ((u8)(KITE_Y0 + (ly)))
#define PX(lx) ((u8)(WX(lx) << 3))
#define PY(ly) ((u8)(WY(ly) << 3))
// The Kite flies down the middle of the two-column channel.
#define KITE_HOME_Y ((u8)(PY(1) + 4))
#define KITE_FOOT_PY ((u8)(PY(KITE_FOOT_Y) + 4))

// KITE-LAYOUT-BEGIN (mirrored by scripts/test_kite_room.py)
// '#' wall  '.' floor  'L' lever plate  'S' cairn plate  'G' goal plate
// 'k' kennel floor  'g' kennel bars  'a' cairn A  'b' cairn B
// 'C' channel (chasm)  'X' crystal lock  'R' entrance reset plate
// Every plate is a BG BGT_SWITCH tile (#1003 keeps bank-1 OBJs for FX).
static const char kite_layout[KITE_H][KITE_W + 1] = {
    "############",
    "#...RR.#kk##",   // kennel floor (8..9, 1..2): the Kite's home
    "#LL.RR.#kk##",   // lever L (1,2); reset plate R (4,1)
    "#LL....#gg##",   // kennel bars (8..9, 3..4)
    "#......#gg##",
    "#......#CC##",   // channel (8..9, 5..15)
    ".......#aa##",   // entrance rows 6..7; cairn A (8..9, 6..7)
    ".......#aa##",
    "#......#CC##",
    "#SS....#CC##",   // cairn plate S (1,9)
    "#SS....#bb##",   // cairn B (8..9, 10..11)
    "#......#bb##",
    "#.......CC##",   // lower hall beside the channel
    "#.......CC##",
    "######XXCC##",   // crystal lock (6..7, 14..15); channel foot
    "######XXCC##",
    "#..........#",   // vault
    "#...GG.....#",
    "#..........#",
    "############",
};
// KITE-LAYOUT-END

static void wset(u8 x, u8 y, u8 t) {
    if (y < ROOM_H) {
        if (x < ROOM_W) room_tilemap[y][x] = t;
        else room_world_extension[y][(u8)(x - ROOM_W)] = t;
    } else room_world_bottom[(u8)(y - ROOM_H)][x] = t;
}

static u8 tile_attr(u8 t) {
    if (t == BGT_CRYSTAL) return BGPAL_CRYSTAL;
    if (t == BGT_DOOR_LOCKED) return BGPAL_CRACK;
    if (t == BGT_PILLAR || t == BGT_VOID) return BGPAL_WALL;
    if (t == BGT_SWITCH || t == BGT_SWITCH_PRESSED) return BGPAL_DOOR;
    return BGPAL_FLOOR;
}

// Write one 2x2 block to the world arrays and, live, to the BG map.
static void block_put(u8 lx, u8 ly, u8 t, u8 live) {
    u8 tt[4], aa[4], i, x = WX(lx), y = WY(ly), attr = tile_attr(t);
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

static u8 plate_tile(u8 down) {
    return down ? BGT_SWITCH_PRESSED : BGT_SWITCH;
}

// Every state-driven block. live == 0 writes the world arrays only.
static void paint(u8 live) {
    block_put(KITE_CH_X, KITE_BARS_Y, kite_open ? BGT_VOID : BGT_DOOR_LOCKED,
        live);
    block_put(KITE_CH_X, KITE_A_Y, kite_a ? BGT_PILLAR : BGT_VOID, live);
    block_put(KITE_CH_X, KITE_B_Y, kite_open ? BGT_PILLAR : BGT_VOID, live);
    block_put(KITE_LOCK_X, KITE_FOOT_Y, kite_lock ? BGT_CRYSTAL : BGT_FLOOR,
        live);
    block_put(KITE_L_X, KITE_L_Y, plate_tile(kite_open), live);
    block_put(KITE_S_X, KITE_S_Y, plate_tile(!kite_a), live);
}

// The Kite's 8x8 box overlaps the 2x2 block at local row ly.
static u8 kite_in_rows(u8 ly) {
    u8 top = PY(ly);
    return (kite_ky + 8 > top && kite_ky < (u8)(top + 16)) ? 1 : 0;
}

// Lowest y the Kite may reach before the next closed block below it.
static u8 kite_stop(void) {
    if (!kite_open && kite_ky < PY(KITE_BARS_Y)) return KITE_HOME_Y;
    if (kite_a && kite_ky < PY(KITE_A_Y)) return (u8)(PY(KITE_A_Y) - 8);
    if (kite_open && kite_ky < PY(KITE_B_Y)) return (u8)(PY(KITE_B_Y) - 8);
    return KITE_FOOT_PY;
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
    kite_refusals++;
    sfx_play(SFX_REFUSE);
    kite_cool = 20;
}

static void commit(void) {
    kite_cool = 20;
    paint(1);
    sfx_play(SFX_DOOR);
}

// Lever: open the bars and raise B, or shut the bars and drop B. Nothing
// rises onto the Kite.
static void press_l(void) {
    if (!kite_open && kite_in_rows(KITE_B_Y)) { refuse(); return; }
    if (kite_open && kite_in_rows(KITE_BARS_Y)) { refuse(); return; }
    kite_open ^= 1;
    commit();
}

static void press_s(void) {
    if (!kite_a && kite_in_rows(KITE_A_Y)) { refuse(); return; }
    kite_a ^= 1;
    commit();
}

static void evict_enemies(void) {
    u8 i;
    for (i = 0; i < MAX_ENTITIES; ++i) {
        entity_t *e = &entities[i];
        if (!(e->flags & EF_ACTIVE) || e->type != ENT_ENEMY) continue;
        if (e->x + 8 < (i16)KITE_KEEP_X0 || e->y + 8 < (i16)KITE_KEEP_Y0)
            continue;
        e->x = (i16)PX(-4);
        e->y = (i16)PY(KITE_ENTRY_Y);
    }
}

// Footprint + apron + the corridor west to the central trail (x11).
static u8 in_zone(u8 ex, u8 ey) {
    if (ex >= (u8)(KITE_X0 - 4) && ey >= KITE_Y0) return 1;
    return (ex >= 11 && ey >= (u8)(WY(KITE_ENTRY_Y) - 1)
        && ey <= (u8)(WY(KITE_ENTRY_Y) + 2)) ? 1 : 0;
}

static void restore(u8 live) {
    kite_open = 0;
    kite_a = 1;
    kite_lock = 1;
    kite_ky = KITE_HOME_Y;
    kite_breath = 0;
    kite_cool = 20;
    paint(live);
}

static u8 charted(void) {
    return (run_state.chart_flags & RUN_CHART_ACTIVE_BIT) ? 1 : 0;
}

// The Kennel's cell: the next free cell below the Ford's candidate `ford`
// (rime_pick_cell's scan order), unless an ambient Law altar owns it.
// kite_cell_candidates in quintra_topology.py mirrors it.
void kite_pick_cell(u8 ford) BANKED {
    if (run_state.bosses_beaten != KITE_STAGE) return;
    while (--ford) {
        if (!rime_cell_free(ford)) continue;
        if (!law_lock_cell_is_altar(ford)) kite_cell = ford;
        return;
    }
}

u8 kite_prepare(void) BANKED {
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
        // Basilisks own the Rime art's bank-1 OBJ tiles; never mix them in.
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
    for (y = 0; y < KITE_H; ++y)
        for (x = 0; x < KITE_W; ++x) {
            char c = kite_layout[y][x];
            t = BGT_FLOOR;
            if (c == '#') t = BGT_WALL;
            else if (c == 'C') t = BGT_VOID;
            else if (c == 'k') t = BGT_FLOOR3;
            else if (c == 'R') t = BGT_SWITCH;
            else if (c == 'G') t = charted() ? BGT_SWITCH_PRESSED : BGT_SWITCH;
            wset(WX(x), WY(y), t);
        }
    restore(0);
    // Always-open apron west of the entrance, then a two-tile corridor on
    // the entrance rows back to the central trail.
    for (y = (u8)(KITE_ENTRY_Y - 1); y <= (u8)(KITE_ENTRY_Y + 2); ++y)
        for (x = (u8)(KITE_X0 - 4); x < KITE_X0; ++x)
            wset(x, WY(y), BGT_FLOOR);
    for (y = KITE_ENTRY_Y; y <= (u8)(KITE_ENTRY_Y + 1); ++y)
        for (x = 11; x < (u8)(KITE_X0 - 4); ++x)
            wset(x, WY(y), BGT_FLOOR);
    on_l = on_s = on_reset = 0;
    kite_resets = kite_refusals = 0;
    kite_frame = 0;
    rime_charge = 0;
    room_freeze_beats = 0;
    rime_live = 6;
    new_monsters_in_room = 1;
    return 1;
}

void kite_reset(void) BANKED {
    restore(1);
    // Puzzle state only: HP, MP and run-long Pack charges are untouched.
    player.x = (i16)PX(1);
    player.y = (i16)PY(KITE_ENTRY_Y - 1);
    if (player.iframes < 45) player.iframes = 45;
    on_reset = on_l = on_s = 1;
    kite_resets++;
    sfx_play(SFX_PORTAL);
    room_shake(1, 10);
}

static void solve(void) {
    u8 t[2] = { BGT_SWITCH_PRESSED, BGT_SWITCH_PRESSED };
    u8 a[2] = { BGPAL_DOOR, BGPAL_DOOR };
    wset(WX(KITE_GOAL_X), WY(KITE_GOAL_Y), BGT_SWITCH_PRESSED);
    wset(WX(KITE_GOAL_X + 1), WY(KITE_GOAL_Y), BGT_SWITCH_PRESSED);
    wait_vbl_done();
    set_bkg_tiles(ROOM_BG_MAP_X(WX(KITE_GOAL_X)),
        ROOM_BG_MAP_Y(WY(KITE_GOAL_Y)), 2, 1, t);
    VBK_REG = 1;
    set_bkg_tiles(ROOM_BG_MAP_X(WX(KITE_GOAL_X)),
        ROOM_BG_MAP_Y(WY(KITE_GOAL_Y)), 2, 1, a);
    VBK_REG = 0;
    // The reward is knowledge: the whole dungeon map, as a Cartographer's
    // Chart reveals it (#283). Idempotent, so no solved bit is needed.
    run_state.dungeon_seen = 0xFF;
    run_state.dungeon_seen_hi = 0xFF;
    run_state.dungeon_seen_xhi = 0xFF;
    run_state.dungeon_seen_xxhi = 0x3F;
    run_state.chart_flags |= RUN_CHART_ACTIVE_BIT;
    hud_show_word(NW_CHART);
    sfx_play(SFX_PUZZLE);
    room_shake(1, 18);
}

static void fly(void) {
    u8 stop = kite_stop();
    // Half a pixel a frame: an unhurried glide that reads as flight.
    if (kite_ky < stop) { if (kite_frame & 1) kite_ky++; return; }
    if (kite_ky != KITE_FOOT_PY || !kite_lock) return;
    // At the channel's foot the Kite breathes on the crystal beside it.
    if (++kite_breath < KITE_BREATH) {
        if (!(kite_breath & 15)) sfx_play(SFX_FIRE);
        return;
    }
    kite_lock = 0;
    block_put(KITE_LOCK_X, KITE_FOOT_Y, BGT_FLOOR, 1);
    sfx_play(SFX_HIT);
    room_shake(1, 12);
}

void kite_tick(void) BANKED {
    u8 on, ok;
    new_monsters_in_room = 1;
    if (kite_cool) kite_cool--;
    // The Kite borrows the Stone Jagger's bank-1 OBJ tile (no Jagger here).
    // Re-copy it now and then: a Pack resume or rime_art_load rewrites it.
    if (!(kite_frame & 31)) tiles_load_kite_tool(RIME_TILE_JAGGER);

    on = foot_on(KITE_RESET_X, KITE_RESET_Y);
    if (on && !on_reset) { kite_reset(); return; }
    on_reset = on;

    // Edges are sampled every frame; the cooldown only gates the press, so
    // a plate never fires late or swallows a fresh step.
    ok = kite_cool ? 0 : 1;
    on = foot_on(KITE_L_X, KITE_L_Y);
    if (ok && ((on && !on_l) || shot_on(KITE_L_X, KITE_L_Y))) {
        press_l();
        ok = 0;
    }
    on_l = on;
    on = foot_on(KITE_S_X, KITE_S_Y);
    if (ok && ((on && !on_s) || shot_on(KITE_S_X, KITE_S_Y))) press_s();
    on_s = on;

    fly();

    if (foot_on(KITE_GOAL_X, KITE_GOAL_Y) && !charted()) solve();

    if (!(++kite_frame & 7)) evict_enemies();
}

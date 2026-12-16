#pragma bank 42   // next to the pivot floors; banks 43 and 44 hold the others
// Fault lines (#1382), the room-trap family's racing hazard. On its beat a
// fault picks a lane: two tile rows, wall to wall, centred on the hero. It
// commits to that lane and never tracks. An amber crack crawls across the
// lane's floor, then a 2x2 band of shards erupts and races along it, the
// cells reverting right behind the head. Touching the band costs a heart,
// once per event, and knocks the hero out of the lane.
//
// It lives in one of trap_hazards.c's wall slots (TRAP_KIND_FAULT): the
// lane's top row in wall_x, the head's column in wall_y, the phase in state
// bits 0..1 (0 idle, 1 crawl, 2 erupt), the direction in bit 2 (0 east,
// 1 west), "this event has hit" in bit 3, and the frame count in
// wall_timer. trap_hazards.c places it (trap_prepare_room) and steps it
// (trap_wall_tick), which boss rooms never run.
//
// Fair by construction: the crack and the shards are written to the BG
// map only, never to the room's tile store, so collision never changes and
// a door is never blocked. Only plain floor cells crack or erupt. The
// crawl warns for at least FAULT_WARN_MIN frames, the lane is committed,
// and it is two tiles tall, so a sidestep always works.

#include <gb/gb.h>
#include <gb/cgb.h>

#include "audio/sfx.h"
#include "core/types.h"
#include "game/combat.h"
#include "game/pickup.h"
#include "game/player.h"
#include "game/room.h"
#include "game/trap_hazards.h"
#include "render/hud.h"
#include "render/tiles.h"

#define world_w (TRAP_S->world_w)
#define world_h (TRAP_S->world_h)

#define FAULT_ENTRY_FRAMES 120   // the first event waits this, plus 0..63
#define FAULT_IDLE_FRAMES  200   // between events
#define FAULT_CRAWL_STEP     2   // frames per column of the crawl (a power of 2)
#define FAULT_WARN_MIN      64   // the eruption never starts sooner
#define FAULT_ERUPT_STEP     3   // frames per column of the eruption
#define FAULT_DAMAGE         2   // one heart
#define FAULT_PUSH          16   // knockback, px, out of the lane
#define FAULT_MIN_CELLS      6   // a lane with less floor is skipped

#define PH_IDLE  0
#define PH_CRAWL 1
#define PH_ERUPT 2
#define ST_WEST  0x04
#define ST_HIT   0x08   // the eruption has hit
#define ST_CRAWLED 0x40 // the crawl has crossed the lane once

// The tile store read directly, as room_tile_at_wide does for a 31x31
// field (bit 7 is a flag; outside the field is wall): tile_at's
// cross-bank call costs ~500 cycles a cell there, and the aim reads up to
// 62 cells in a frame.
static u8 tile_at(u8 x, u8 y) {
    if (x >= world_w || y >= world_h) return BGT_WALL;
    if (y < ROOM_H) {
        if (x < ROOM_W) return (u8)(room_tilemap[y][x] & 0x7F);
        return (u8)(room_world_extension[y][x - ROOM_W] & 0x7F);
    }
    return (u8)(room_world_bottom[y - ROOM_H][x] & 0x7F);
}

// Plain floor that keeps the floor palette. BGT_FLOOR2 is left alone: it
// is also a press plate (grey at rest, amber in its warning), an ice
// bridge (crystal) and the pivot's centre, whose colours a revert to
// BGPAL_FLOOR would wipe.
static u8 plain_floor(u8 t) {
    return t == BGT_FLOOR || t == BGT_FLOOR3;
}

// The BG map only (tile in VRAM bank 0, attribute in bank 1); the tile
// store, and so collision, never changes.
static void paint(u8 x, u8 y, u8 tile, u8 attr) {
    u8 mx = ROOM_BG_MAP_X(x), my = ROOM_BG_MAP_Y(y);
    VBK_REG = 0;
    set_bkg_tiles(mx, my, 1, 1, &tile);
    VBK_REG = 1;
    set_bkg_tiles(mx, my, 1, 1, &attr);
    VBK_REG = 0;
}

// One column of the lane: 0 restores the floor, 1 cracks it (amber), 2
// raises shards. Returns 1 when either cell is plain floor.
static u8 paint_column(u8 row, u8 col, u8 how) {
    u8 j, t, any = 0;
    for (j = 0; j < 2; ++j) {
        t = tile_at(col, (u8)(row + j));
        if (!plain_floor(t)) continue;
        any = 1;
        if (how == 2) paint(col, (u8)(row + j), BGT_SPIKES, BGPAL_CRACK);
        else paint(col, (u8)(row + j), t, how ? BGPAL_CRACK : BGPAL_FLOOR);
    }
    return any;
}

void trap_fault_place(u8 seed) BANKED {
    u8 slot = trap_wall_count;
    if (slot >= TRAP_WALL_MAX) return;
    trap_wall_x[slot] = 0;
    trap_wall_y[slot] = 0;
    trap_wall_state[slot] = TRAP_KIND_FAULT;
    // Counted down: the first event waits FAULT_ENTRY_FRAMES + 0..63.
    trap_wall_timer[slot] = (u8)(FAULT_ENTRY_FRAMES + (seed & 63));
    trap_wall_count = (u8)(slot + 1);
}

// Aims at the hero's two rows and commits. Returns 0 when the lane has
// too little floor to be worth a crack.
static u8 fault_aim(u8 i) {
    // The hero's body is y+4..y+15: rows (y+4)>>3 and the one below it.
    u8 row = (u8)(((i16)player.y + 4) >> 3), col, cells = 0;
    if (row < 1) row = 1;
    if (row > (u8)(world_h - 3)) row = (u8)(world_h - 3);
    for (col = 0; col < world_w && cells < FAULT_MIN_CELLS; ++col) {
        cells += plain_floor(tile_at(col, row));
        cells += plain_floor(tile_at(col, (u8)(row + 1)));
    }
    if (cells < FAULT_MIN_CELLS) return 0;
    trap_wall_x[i] = row;
    // It starts at the wall farther from the hero, for the longer warning.
    if (((i16)player.x + 8) < ((i16)world_w << 2)) {
        trap_wall_state[i] = (u8)(TRAP_KIND_FAULT | ST_WEST | PH_CRAWL);
        trap_wall_y[i] = (u8)(world_w - 1);
    } else {
        trap_wall_state[i] = (u8)(TRAP_KIND_FAULT | PH_CRAWL);
        trap_wall_y[i] = 0;
    }
    trap_wall_timer[i] = 0;
    sfx_play(SFX_TICK);
    return 1;
}

// The band covers columns head and head - 1 (behind it) of the lane.
// Returns 1 when the hit is fatal.
static u8 fault_hit(u8 i, u8 head) {
    i16 px = (i16)player.x, py = (i16)player.y;
    i16 top = (i16)trap_wall_x[i] << 3, lx;
    i8 dir;
    u8 k;
    lx = (trap_wall_state[i] & ST_WEST) ? (i16)head << 3
        : ((i16)head - 1) << 3;
    // The band against the hero's body (x+3..x+12, y+4..y+15).
    if (px + 12 < lx || px + 3 >= lx + 16
        || py + 15 < top || py + 4 >= top + 16) return 0;
    if (player.iframes || player.shield_timer) return 0;
    // Only where shards stand: a band over no floor is no band.
    {
        u8 c = (u8)(lx >> 3), r = trap_wall_x[i];
        if (!plain_floor(tile_at(c, r)) && !plain_floor(tile_at(c, (u8)(r + 1)))
            && !plain_floor(tile_at((u8)(c + 1), r))
            && !plain_floor(tile_at((u8)(c + 1), (u8)(r + 1)))) return 0;
    }
    trap_wall_state[i] |= ST_HIT;
    // Out of the lane, to the side the hero stands on.
    dir = (py + 10) < top + 8 ? -1 : 1;
    for (k = 0; k < FAULT_PUSH; ++k) {
        if (!room_player_push_clear(px, py + dir)) break;
        py += dir;
    }
    player.y = (ppos_t)py;
    g_hitstop = 2;
    room_shake(2, 8);
    sfx_play(SFX_HURT);
    if (player.hp > FAULT_DAMAGE) {
        player.hp = (u8)(player.hp - FAULT_DAMAGE);
        player.iframes = 60;
        hud_redraw_hp();
        return 0;
    }
    player.hp = 0;
    if (pickup_try_phoenix_revive()) {
        if (player.iframes < 120) player.iframes = 120;
        return 0;
    }
    return 1;
}

u8 trap_fault_tick(u8 i) BANKED {
    u8 state = trap_wall_state[i];
    u8 phase = (u8)(state & 3), west = (u8)(state & ST_WEST);
    u8 row = trap_wall_x[i], head = trap_wall_y[i];
    u8 t;
    if (phase == PH_IDLE) {
        if (trap_wall_timer[i]) {
            --trap_wall_timer[i];
            return 0;
        }
        if (!fault_aim(i)) trap_wall_timer[i] = FAULT_IDLE_FRAMES;
        return 0;
    }
    t = ++trap_wall_timer[i];
    if (phase == PH_CRAWL) {
        // The crack advances one column every FAULT_CRAWL_STEP frames. Past
        // the far wall it starts over, repainting, so a cell a camera
        // stream wiped is amber again within one pass.
        if (!(t & (FAULT_CRAWL_STEP - 1))) {
            paint_column(row, head, 1);
            head = west ? (head ? (u8)(head - 1) : 0xFF) : (u8)(head + 1);
            if (head >= world_w) {
                head = west ? (u8)(world_w - 1) : 0;
                state |= ST_CRAWLED;
                trap_wall_state[i] = state;
            }
            trap_wall_y[i] = head;
        }
        // At least one whole pass, and never sooner than FAULT_WARN_MIN.
        if (!(state & ST_CRAWLED) || t < FAULT_WARN_MIN) return 0;
        // Erupt from the same wall the crack started at.
        trap_wall_state[i] = (u8)((state & ~(3 | ST_CRAWLED)) | PH_ERUPT);
        trap_wall_y[i] = west ? (u8)(world_w - 1) : 0;
        trap_wall_timer[i] = 0;
        sfx_play(SFX_HIT);
        room_shake(1, 4);
        return 0;
    }
    // PH_ERUPT: the head raises shards; two columns behind it (so the band
    // is two wide), the floor comes back.
    if (t >= FAULT_ERUPT_STEP) {
        u8 tail;
        trap_wall_timer[i] = 0;
        if (head < world_w) paint_column(row, head, 2);
        tail = west ? (u8)(head + 2) : (u8)(head - 2);
        if (tail < world_w) paint_column(row, tail, 0);
        if (head >= world_w && tail >= world_w) {
            // Past the far wall: the event is over.
            trap_wall_state[i] = (u8)(TRAP_KIND_FAULT | (state & ST_WEST));
            trap_wall_timer[i] = FAULT_IDLE_FRAMES;
            return 0;
        }
        head = west ? (u8)(head - 1) : (u8)(head + 1);
        trap_wall_y[i] = head;
    }
    if (state & ST_HIT) return 0;
    // The band is the last head painted and the column behind it.
    head = west ? (u8)(head + 1) : (u8)(head - 1);
    if (head >= world_w) return 0;
    return fault_hit(i, head);
}

void trap_fault_resume(void) BANKED {
    u8 i;
    for (i = 0; i < trap_wall_count; ++i) {
        if ((trap_wall_state[i] & TRAP_KIND_MASK) != TRAP_KIND_FAULT) continue;
        if (!(trap_wall_state[i] & 3)) continue;
        trap_wall_state[i] = (u8)(TRAP_KIND_FAULT | (trap_wall_state[i] & ST_WEST));
        trap_wall_timer[i] = FAULT_ENTRY_FRAMES;
    }
}

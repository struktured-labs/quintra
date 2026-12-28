#pragma bank 48   // own bank: 43 overflowed once the hazard trunks met (#1371)
// Pendulum blades (#1375), the room-trap family's swinging hazard. It lives
// in one of trap_hazards.c's wall slots (TRAP_KIND_PENDULUM); trap_hazards.c
// places it (trap_prepare_room) and steps it (trap_wall_tick), and room_draw
// draws it (trap_pendulum_draw, just before room_draw_overlays, #1631). The small tile helpers below are copies of
// trap_hazards.c's: placement visits many cells, and a banked call per cell
// would put room setup on the seam budget.

#include <gb/gb.h>
#include <gb/cgb.h>

#include "audio/sfx.h"
#include "core/types.h"
#include "game/combat.h"
#include "game/enemy_new_ai.h"
#include "game/entity.h"
#include "game/pickup.h"
#include "game/player.h"
#include "game/procgen.h"
#include "game/room.h"
#include "game/run_state.h"
#include "game/trap_hazards.h"
#include "game/water_ride.h"
#include "render/hud.h"
#include "render/pendulum_art.h"
#include "render/tiles.h"

#define world_w (TRAP_S->world_w)
#define world_h (TRAP_S->world_h)

static u8 tile_at(u8 x, u8 y) {
    return room_tile_at_px((i16)x << 3, (i16)y << 3);
}

// The tile store read directly, as room_tile_at_wide does for a 31x31
// field (bit 7 is a flag; outside the field is wall). tile_at goes through
// a cross-bank call there, which made each site try cost ~3k cycles.
static u8 raw_at(u8 x, u8 y) {
    if (x >= world_w || y >= world_h) return BGT_WALL;
    if (y < ROOM_H) {
        if (x < ROOM_W) return (u8)(room_tilemap[y][x] & 0x7F);
        return (u8)(room_world_extension[y][x - ROOM_W] & 0x7F);
    }
    return (u8)(room_world_bottom[y - ROOM_H][x] & 0x7F);
}

static void set_raw(u8 x, u8 y, u8 tile) {
    if (y < ROOM_H) {
        if (x < ROOM_W) room_tilemap[y][x] = tile;
        else room_world_extension[y][x - ROOM_W] = tile;
    } else room_world_bottom[y - ROOM_H][x] = tile;
}

static void put_live(u8 x, u8 y, u8 tile, u8 attr) {
    set_raw(x, y, tile);
    VBK_REG = 0;
    set_bkg_tiles(ROOM_BG_MAP_X(x), ROOM_BG_MAP_Y(y), 1, 1, &tile);
    VBK_REG = 1;
    set_bkg_tiles(ROOM_BG_MAP_X(x), ROOM_BG_MAP_Y(y), 1, 1, &attr);
    VBK_REG = 0;
}

static u8 plain_floor(u8 t) {
    return t == BGT_FLOOR || t == BGT_FLOOR2 || t == BGT_FLOOR3;
}

static u8 door_near(i8 x0, i8 y0, i8 x1, i8 y1) {
    i8 x, y;
    if (x0 < 0) x0 = 0;
    if (y0 < 0) y0 = 0;
    if (x1 >= (i8)world_w) x1 = (i8)(world_w - 1);
    if (y1 >= (i8)world_h) y1 = (i8)(world_h - 1);
    for (y = y0; y <= y1; ++y)
        for (x = x0; x <= x1; ++x) {
            u8 t = tile_at((u8)x, (u8)y);
            if (t == BGT_DOOR) return 1;
            if (t == BGT_PILLAR && (x == 0 || y == 0
                || x == (i8)(world_w - 1) || y == (i8)(world_h - 1))) return 1;
        }
    return 0;
}

static u8 body_near(u8 x0, u8 y0, u8 x1, u8 y1) {
    u8 i;
    i16 l = (i16)x0 << 3, t = (i16)y0 << 3;
    i16 r = ((i16)x1 << 3) + 8, b = ((i16)y1 << 3) + 8;
    for (i = 0; i < MAX_ENTITIES; ++i) {
        i16 ex, ey;
        if (!(entities[i].flags & EF_ACTIVE)) continue;
        if (entities[i].type == ENT_PROJECTILE || entities[i].type == ENT_FX)
            continue;
        ex = FIX8_TO_INT(entities[i].x);
        ey = FIX8_TO_INT(entities[i].y);
        if (ex + 16 > l && ex < r && ey + 16 > t && ey < b) return 1;
    }
    return 0;
}

static u8 near_hero(u8 cx, u8 cy, u8 dist) {
    u8 hx = (u8)((player.x + 8) >> 3);
    u8 hy = (u8)((player.y + 12) >> 3);
    u8 dx = hx > cx ? (u8)(hx - cx) : (u8)(cx - hx);
    u8 dy = hy > cy ? (u8)(hy - cy) : (u8)(cy - hy);
    return (u8)(dx + dy) < dist;
}

static u8 law_cell(u8 x, u8 y) {
    if (!procgen_current_room_is_large) return 0;
    return (y >= 3 && y <= 7 && x >= 19)
        || (x >= 24 && x <= 28 && y >= 22);
}

// ---- Pendulum blades (#1375) ---------------------------------------------
// A 2x2 steel blade on a chain swings from an iron pivot across a lane, on a
// fixed 2-second beat. It hangs from the ceiling, so from above its path is
// a straight line through the pivot: PEND_AMP px either side of it. Near
// each end it slows (a sine), flashes and the floor there glows amber, so
// the reach is shown before it bites; the blade spends most of each beat
// away from any one row, so a hero who waits for it can always walk past.
// It owns OAM 34..39 (pivot, head, chain link) and bank-1 OBJ tiles 208..213,
// which only the Basilisk and Fuse Hurler borrow (never in a pendulum room).

#define PEND_TRIES 64      // candidate sites tried at room build
#define PEND_PERIOD   120  // frames for a full swing there and back
#define PEND_HALF      60
#define PEND_AMP       24  // px from the pivot to either end of the swing
#define PEND_END       23  // |offset| at which the head flashes: ~13 frames at each end
#define PEND_DAMAGE     2  // half hearts: one heart
#define PEND_PUSH      12  // px of knockback along the swing
// Only the boss shot atlas writes 208..213 there, and no boss room has a trap.
// They were 30..35, which the bullet kit's art (30..39) took in any room with a
// patterned volley (#1938).
#define PEND_TILE      208 // bank-1 OBJ: head TL TR BL BR, pivot, chain

// The pose the tick last stepped to, drawn by trap_pendulum_draw inside
// room_draw's guarded build (#1631). pend_pose_set is 0 until the first tick
// of the room, which draws nothing yet, as before.
static i8 pend_pose_off;
static u8 pend_pose_set;
#define PEND_PROP    0x08  // OBJ palette 0 (steel), VRAM bank 1
#define PEND_FLASH   0x0B  // palette 3 at the ends of the swing
// round(PEND_AMP * sin(pi * k / PEND_HALF)) for k = 0..PEND_HALF-1.
static const u8 pend_sine[PEND_HALF] = {
     0,  1,  3,  4,  5,  6,  7,  9, 10, 11, 12, 13, 14, 15, 16,
    17, 18, 19, 19, 20, 21, 21, 22, 22, 23, 23, 23, 24, 24, 24,
    24, 24, 24, 24, 23, 23, 23, 22, 22, 21, 21, 20, 19, 19, 18,
    17, 16, 15, 14, 13, 12, 11, 10,  9,  7,  6,  5,  4,  3,  1,
};

static i8 pend_offset(u8 t) {
    return t < PEND_HALF ? (i8)pend_sine[t] : (i8)-(i8)pend_sine[t - PEND_HALF];
}

// The swing's centre in world px (the pivot tile's bottom-right corner).
static i16 pend_cx(u8 i) { return ((i16)trap_wall_x[i] + 1) << 3; }
static i16 pend_cy(u8 i) { return ((i16)trap_wall_y[i] + 1) << 3; }

// The band the head sweeps (2 tiles wide, 8 long) plus a tile of floor on
// each side: all plain floor, away from doors, the hero's arrival, bodies
// and the other traps. A pendulum never closes a route: it only times it.
static u8 pend_site_ok(u8 x, u8 y, u8 axis) {
    u8 i, j, x0, y0, x1, y1;
    if (axis) {
        if (x < 4 || y < 2) return 0;
        x0 = (u8)(x - 3); x1 = (u8)(x + 4); y0 = (u8)(y - 1); y1 = (u8)(y + 2);
    } else {
        if (x < 2 || y < 4) return 0;
        x0 = (u8)(x - 1); x1 = (u8)(x + 2); y0 = (u8)(y - 3); y1 = (u8)(y + 4);
    }
    if (x1 >= (u8)(world_w - 1) || y1 >= (u8)(world_h - 1)) return 0;
    // The cheap tests first: the scan runs inside the room build.
    if (near_hero(x, y, 10)) return 0;
    for (i = 0; i < trap_wall_count; ++i) {
        u8 ddx = trap_wall_x[i] > x ? (u8)(trap_wall_x[i] - x)
            : (u8)(x - trap_wall_x[i]);
        u8 ddy = trap_wall_y[i] > y ? (u8)(trap_wall_y[i] - y)
            : (u8)(y - trap_wall_y[i]);
        if ((u8)(ddx + ddy) < 8) return 0;
    }
    for (j = y0; j <= y1; ++j)
        for (i = x0; i <= x1; ++i) {
            if (!plain_floor(raw_at(i, j))) return 0;
            if (law_cell(i, j)) return 0;
        }
    // The entity walk (32 slots) and the door scan last: few sites get here.
    if (body_near(x0, y0, x1, y1)) return 0;
    return !door_near((i8)(x0 - 3), (i8)(y0 - 3), (i8)(x1 + 3), (i8)(y1 + 3));
}

// The two floor cells at each end of the swing. The end the blade dwells
// at glows amber; the other goes back to plain floor.
static void pend_ends(u8 i, u8 far_end) {
    u8 x = trap_wall_x[i], y = trap_wall_y[i], k;
    u8 lo = far_end ? BGPAL_FLOOR : BGPAL_CRACK;
    u8 hi = far_end ? BGPAL_CRACK : BGPAL_FLOOR;
    for (k = 0; k < 2; ++k) {
        if (trap_wall_state[i] & 4) {
            put_live((u8)(x - 3), (u8)(y + k), BGT_FLOOR2, lo);
            put_live((u8)(x + 4), (u8)(y + k), BGT_FLOOR2, hi);
        } else {
            put_live((u8)(x + k), (u8)(y - 3), BGT_FLOOR2, lo);
            put_live((u8)(x + k), (u8)(y + 4), BGT_FLOOR2, hi);
        }
    }
}

void trap_pendulum_place(u8 seed) BANKED {
    u16 n = (u16)world_w * world_h;
    u16 k, start = (u16)((u16)seed * 53u % n);
    u8 slot = trap_wall_count;
    u8 x = (u8)(start % world_w), y = (u8)(start / world_w);
    // Never beside the new monsters: the Basilisk's and Fuse Hurler's art
    // takes its tiles and the specialists its OAM.
    if (slot >= TRAP_WALL_MAX || new_monsters_in_room) return;
    // Up to PEND_TRIES cells, 13 apart (13 is prime to 31x31), stepping x
    // and y rather than dividing: the scan runs inside the room build. A
    // whole-room scan (961 sites, two axes each, a floor box and a door
    // scan) held the build for hundreds of frames when nothing fit.
    for (k = 0; k < n && k < PEND_TRIES; ++k) {
        u8 axis = (u8)((seed >> 7) & 1);
        if (k) {
            x = (u8)(x + 13);
            while (x >= world_w) { x = (u8)(x - world_w); ++y; }
            if (y >= world_h) y = (u8)(y - world_h);
        }
        if (!pend_site_ok(x, y, axis)) {
            axis ^= 1;
            if (!pend_site_ok(x, y, axis)) continue;
        }
        trap_wall_x[slot] = x;
        trap_wall_y[slot] = y;
        trap_wall_state[slot] = (u8)(TRAP_KIND_PENDULUM | (axis << 2));
        // It starts resting at one end of its swing, flashing: the first
        // thing the hero sees is the blade at its reach.
        trap_wall_timer[slot] = PEND_HALF / 2;
        trap_wall_count++;
        trap_pend_live = (u8)(slot + 1);
        pend_pose_set = 0;
        entity_oam_top = PEND_OAM_LO;   // the entity pass stops below it
        if (axis) {
            set_raw((u8)(x - 3), y, BGT_FLOOR2);
            set_raw((u8)(x - 3), (u8)(y + 1), BGT_FLOOR2);
            set_raw((u8)(x + 4), y, BGT_FLOOR2);
            set_raw((u8)(x + 4), (u8)(y + 1), BGT_FLOOR2);
        } else {
            set_raw(x, (u8)(y - 3), BGT_FLOOR2);
            set_raw((u8)(x + 1), (u8)(y - 3), BGT_FLOOR2);
            set_raw(x, (u8)(y + 4), BGT_FLOOR2);
            set_raw((u8)(x + 1), (u8)(y + 4), BGT_FLOOR2);
        }
        VBK_REG = 1;
        set_sprite_data(PEND_TILE, PENDULUM_ART_TILES, pendulum_art);
        VBK_REG = 0;
        return;
    }
}

// A Basilisk or Fuse Hurler that a wave brings in mid-room loads its art
// over the blade's tiles and draws its specialists in OAM 35..39: the
// pendulum retires for the rest of the room (trap_pend_live = 0 gives the
// entity pass its cells back) and parks what it drew this frame.
static u8 pend_retire(void) {
    u8 n;
    if (!new_monsters_in_room) return 0;
    trap_pend_live = 0;
    entity_oam_top = 40;
    for (n = PEND_OAM_LO; n < 40; ++n) shadow_OAM[n].y = 0;
    return 1;
}

// Returns 1 when the blade's hit is fatal.
static u8 pend_hit(u8 i, i16 hx, i16 hy, i8 v) {
    i16 px = (i16)player.x, py = (i16)player.y;
    i8 dir;
    u8 k, axis = (u8)(trap_wall_state[i] & 4);
    // The head's 12x12 core against the hero's body (x+3..x+12, y+4..y+15).
    if (px + 12 < hx - 6 || px + 3 >= hx + 6
        || py + 15 < hy - 6 || py + 4 >= hy + 6) return 0;
    if (player.iframes || player.shield_timer) return 0;
    // Knocked across the swing, out of the band, to the side the hero
    // stands on. Knocked along it, the hero would land ahead of the blade
    // and meet it again as the i-frames ran out.
    {
        i16 d = axis ? (py + 10) - hy : (px + 8) - hx;
        dir = d > 0 ? 1 : d < 0 ? -1 : (v >= 0 ? 1 : -1);
    }
    for (k = 0; k < PEND_PUSH; ++k) {
        i16 nx = axis ? px : px + dir, ny = axis ? py + dir : py;
        if (!room_player_push_clear(nx, ny)) break;
        px = nx; py = ny;
    }
    player.x = (ppos_t)px;
    player.y = (ppos_t)py;
    g_hitstop = 2;
    room_shake(2, 8);
    sfx_play(SFX_HURT);
    if (player.hp > PEND_DAMAGE) {
        player.hp = (u8)(player.hp - PEND_DAMAGE);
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

static void pend_cell(u8 n, i16 wx, i16 wy, u8 tile, u8 prop) {
    OAM_item_t *it = &shadow_OAM[n];
    i16 sx = wx - room_camera_x + 8, sy = wy - room_camera_y + 16;
    if (sx <= 0 || sx >= 168 || sy <= 0 || sy >= 160) {
        it->y = 0;
        return;
    }
    it->y = (u8)sy;
    it->x = (u8)sx;
    it->tile = tile;
    it->prop = prop;
}

// Drawn by trap_pendulum_draw from room_draw, after the entity pass (which
// stops at entity_oam_top = 34) and before room_draw_overlays: Will MAX art
// and the Tide Vortex, drawn there, take 34..35 back while they show, and
// the line cap (oam_cap_end) then sees every cell that will be shown.
static void pend_draw(u8 i, i8 off) {
    u8 prop = (u8)(off >= PEND_END || off <= -PEND_END ? PEND_FLASH : PEND_PROP);
    i16 cx = pend_cx(i), cy = pend_cy(i), hx = cx, hy = cy;
    if (trap_wall_state[i] & 4) hx += off; else hy += off;
    pend_cell(PEND_OAM_LO, cx - 4, cy - 4, PEND_TILE + 4, PEND_PROP);
    pend_cell(PEND_OAM_LO + 1, hx - 8, hy - 8, PEND_TILE, prop);
    pend_cell(PEND_OAM_LO + 2, hx, hy - 8, PEND_TILE + 1, prop);
    pend_cell(PEND_OAM_LO + 3, hx - 8, hy, PEND_TILE + 2, prop);
    pend_cell(PEND_OAM_LO + 4, hx, hy, PEND_TILE + 3, prop);
    pend_cell(PEND_OAM_LO + 5, ((cx + hx) >> 1) - 4, ((cy + hy) >> 1) - 4,
        PEND_TILE + 5, PEND_PROP);
}

u8 trap_pendulum_tick(u8 i) BANKED {
    u8 t = trap_wall_timer[i], fatal;
    i8 off, prev;
    i16 hx, hy;
    // Retired (a room build clears trap_pend_live; a retired slot stays put
    // in the wall list).
    if (!trap_pend_live || pend_retire()) return 0;
    if (water_ride_mode) {
        // Held while the hero rides the Tide Raft on water, where the blade
        // cannot reach: park what it drew, never the raft's own 36..38.
        shadow_OAM[PEND_OAM_LO].y = shadow_OAM[PEND_OAM_LO + 1].y = 0;
        shadow_OAM[PEND_OAM_LO + 5].y = 0;
        return 0;
    }
    t = (u8)(t + 1 >= PEND_PERIOD ? 0 : t + 1);
    trap_wall_timer[i] = t;
    off = pend_offset(t);
    // The extremes: the floor at the reach glows, and a click when near.
    if (t == PEND_HALF / 2 || t == PEND_HALF + PEND_HALF / 2) {
        pend_ends(i, t == PEND_HALF / 2);
        if (near_hero(trap_wall_x[i], trap_wall_y[i], 12)) sfx_play(SFX_TICK);
    }
    hx = pend_cx(i);
    hy = pend_cy(i);
    if (trap_wall_state[i] & 4) hx += off; else hy += off;
    prev = pend_offset((u8)(t ? t - 1 : PEND_PERIOD - 1));
    fatal = pend_hit(i, hx, hy, (i8)(off - prev));
    // #1631: the tick runs in the update, outside room_draw's guarded build.
    // Its OAM writes reached the screen on a lag frame's VBlank (which then
    // copies shadow OAM as it stands) past the line cap of the build before:
    // the cap counted a Will MAX art in 34..35, the art ended, the tick drew
    // the pivot and head there, and a stage-4 court line showed 11 OBJs.
    // Only the pose is kept here; trap_pendulum_draw draws it in the build.
    pend_pose_off = off;
    pend_pose_set = 1;
    return fatal;
}

void trap_pendulum_draw(void) BANKED {
    // A Basilisk or Fuse Hurler's cells (35..39, drawn in the entity pass)
    // keep their place until the tick retires the blade (pend_retire).
    if (!pend_pose_set || water_ride_mode || new_monsters_in_room) return;
    pend_draw((u8)(trap_pend_live - 1), pend_pose_off);
}

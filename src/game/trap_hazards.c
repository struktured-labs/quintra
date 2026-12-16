#pragma bank 44   // new files pin to bank 32 and up (Makefile); autobank left bank 12 short
// Room traps (#pit / wall spikes). Pits are 2x2 holes in open floor: walk
// in and the fall is fatal unless a second chance (Phoenix Thread, then
// Last Light, then the Farfold Crown) answers it, exactly as when the
// hearts run out. Wall traps are wall faces that warn in amber, then push
// a 2x2 bed of the ordinary floor spikes out into the room, then pull it
// back. Both are authored after the room's terrain from the run seed and
// the dungeon cell, so a revisit or a Continue rebuilds the same traps
// without touching procgen's RNG stream (the C/Rust parity check).

#include <gb/gb.h>
#include <gb/cgb.h>

#include "audio/sfx.h"
#include "core/types.h"
#include "game/boss_rush.h"
#include "game/dungeon_director.h"
#include "game/entity.h"
#include "game/law_lock.h"
#include "game/pickup.h"
#include "game/player.h"
#include "game/procgen.h"
#include "game/puzzle.h"
#include "game/room.h"
#include "game/run_state.h"
#include "game/stage_event.h"
#include "game/trap_hazards.h"
#include "game/trap_sentry.h"
#include "generated/enemies.h"
#include "game/waygear.h"
#include "render/hud.h"
#include "render/tiles.h"

// Idle, warning and out lengths in frames. The warning is longer than a
// dodge-dash and the bed is only two tiles deep, so a hero who sees the
// amber face always has time to step clear.
#define WALL_IDLE_FRAMES 72
#define WALL_WARN_FRAMES 40
#define WALL_OUT_FRAMES  44

#define world_w (TRAP_S->world_w)
#define world_h (TRAP_S->world_h)

static u8 tile_at(u8 x, u8 y) {
    return room_tile_at_px((i16)x << 3, (i16)y << 3);
}

static void set_raw(u8 x, u8 y, u8 tile) {
    if (y < ROOM_H) {
        if (x < ROOM_W) room_tilemap[y][x] = tile;
        else room_world_extension[y][x - ROOM_W] = tile;
    } else room_world_bottom[y - ROOM_H][x] = tile;
}

// The caller has waited for VBlank once for the whole batch.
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

static u8 trap_hash(u8 salt) {
    u16 h = (u16)run_state.run_seed ^ (u16)(run_state.run_seed >> 16);
    h ^= (u16)((u16)run_state.bosses_beaten << 11);
    h ^= (u16)((u16)run_state_dungeon_local() * 0x9E37u);
    h ^= (u16)((u16)salt << 5);
    h ^= (u16)(h << 7);
    h ^= (u16)(h >> 9);
    h ^= (u16)(h << 8);
    return (u8)(h ^ (h >> 8));
}

// Any doorway in the box (x0..x1, y0..y1), clipped to the room: an open
// door, or a closed Law Lock gate (a pillar pair on the room's edge).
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

// Any active body (enemy, pickup, fixture) whose 16x16 box touches tiles
// x0..x1, y0..y1.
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

// Ambient Law architecture rewrites these cells when its altar turns.
static u8 law_cell(u8 x, u8 y) {
    if (!procgen_current_room_is_large) return 0;
    return (y >= 3 && y <= 7 && x >= 19)
        || (x >= 24 && x <= 28 && y >= 22);
}

// ---- Pits ----------------------------------------------------------------

// A pit at (x,y)..(x+1,y+1) needs a 6x6 window of plain floor around it,
// so a two-tile lane (the hero's width) always runs round the hole and it
// can never cut a route. It keeps four tiles from every door, five from
// where the hero arrives, and off the door-to-door cross.
static u8 pit_site_ok(u8 x, u8 y) {
    u8 i, j;
    if (x < 3 || y < 3 || (u8)(x + 5) > world_w || (u8)(y + 5) > world_h)
        return 0;
    // Never on the straight lanes between the core's opposite doorways
    // (columns 9-10, rows 8-9), which wide rooms also use as their seams.
    if (x == 8 || x == 10 || y == 8) return 0;
    for (j = (u8)(y - 2); j <= (u8)(y + 3); ++j)
        for (i = (u8)(x - 2); i <= (u8)(x + 3); ++i) {
            if (!plain_floor(tile_at(i, j))) return 0;
            if (law_cell(i, j)) return 0;
        }
    if (near_hero((u8)(x + 1), (u8)(y + 1), 6)) return 0;
    if (body_near((u8)(x - 1), (u8)(y - 1), (u8)(x + 2), (u8)(y + 2)))
        return 0;
    return !door_near((i8)(x - 4), (i8)(y - 4), (i8)(x + 5), (i8)(y + 5));
}

static void place_pits(u8 want, u8 seed) {
    u8 cols = (u8)((world_w - 6) >> 1); // even x from 4
    u8 rows = (u8)((world_h - 6) >> 1); // even y from 4
    u16 n, k, start;
    u8 step;
    if (world_w < 10 || world_h < 10) return;
    n = (u16)cols * rows;
    start = (u16)(seed % n);
    // A prime stride that does not divide n visits every candidate once.
    step = (n % 7u) ? 7 : (n % 11u) ? 11 : 1;
    for (k = 0; k < n && trap_pit_count < want; ++k) {
        u16 c = (u16)((start + k * step) % n);
        u8 x = (u8)(4 + ((c % cols) << 1));
        u8 y = (u8)(4 + ((c / cols) << 1));
        if (!pit_site_ok(x, y)) continue;
        set_raw(x, y, BGT_PIT);
        set_raw((u8)(x + 1), y, BGT_PIT);
        set_raw(x, (u8)(y + 1), BGT_PIT);
        set_raw((u8)(x + 1), (u8)(y + 1), BGT_PIT);
        trap_pit_count++;
    }
}

// ---- Wall traps ------------------------------------------------------------

static const i8 face_dx[4] = { 1, 1, 0, 0 };
static const i8 face_dy[4] = { 0, 0, 1, 1 };
static const i8 in_dx[4]   = { 0, 0, 1, -1 };
static const i8 in_dy[4]   = { 1, -1, 0, 0 };

// Two wall tiles facing a 2x3 apron of plain floor (the spikes fill the
// first two rows; the third keeps the bed from sealing a corridor).
static u8 wall_site_ok(u8 x, u8 y, u8 dir) {
    u8 k, d;
    i8 cx, cy;
    for (k = 0; k < 2; ++k) {
        cx = (i8)(x + face_dx[dir] * k);
        cy = (i8)(y + face_dy[dir] * k);
        if (cx < 0 || cy < 0 || cx >= (i8)world_w || cy >= (i8)world_h)
            return 0;
        if (tile_at((u8)cx, (u8)cy) != BGT_WALL) return 0;
        for (d = 1; d <= 3; ++d) {
            i8 px = (i8)(cx + in_dx[dir] * d);
            i8 py = (i8)(cy + in_dy[dir] * d);
            if (px < 0 || py < 0 || px >= (i8)world_w || py >= (i8)world_h)
                return 0;
            if (!plain_floor(tile_at((u8)px, (u8)py))) return 0;
            if (law_cell((u8)px, (u8)py)) return 0;
        }
    }
    for (k = 0; k < trap_wall_count; ++k) {
        u8 ddx = trap_wall_x[k] > x ? (u8)(trap_wall_x[k] - x)
            : (u8)(x - trap_wall_x[k]);
        u8 ddy = trap_wall_y[k] > y ? (u8)(trap_wall_y[k] - y)
            : (u8)(y - trap_wall_y[k]);
        if ((u8)(ddx + ddy) < 6) return 0;
    }
    if (near_hero(x, y, 6)) return 0;
    return !door_near((i8)(x - 3), (i8)(y - 3), (i8)(x + 4), (i8)(y + 4));
}

static void place_walls(u8 want, u8 seed) {
    u16 n = (u16)world_w * world_h;
    u16 k, start = (u16)((u16)seed * 37u % n);
    for (k = 0; k < n && trap_wall_count < want; ++k) {
        u16 c = (u16)((start + k * 11u) % n);
        u8 x = (u8)(c % world_w);
        u8 y = (u8)(c / world_w);
        u8 dir;
        if (tile_at(x, y) != BGT_WALL) continue;
        for (dir = 0; dir < 4; ++dir) {
            if (!wall_site_ok(x, y, dir)) continue;
            trap_wall_x[trap_wall_count] = x;
            trap_wall_y[trap_wall_count] = y;
            trap_wall_state[trap_wall_count] = (u8)(dir << 2);   // idle
            // Staggered starts make a row of faces fire as a ripple.
            trap_wall_timer[trap_wall_count] =
                (u8)(WALL_IDLE_FRAMES - 24 - trap_wall_count * 30);
            set_raw(x, y, BGT_ARROW_TRAP);
            set_raw((u8)(x + face_dx[dir]), (u8)(y + face_dy[dir]),
                BGT_ARROW_TRAP);
            trap_wall_count++;
            break;
        }
    }
}

static void wall_paint(u8 i, u8 phase) {
    u8 x = trap_wall_x[i], y = trap_wall_y[i], dir = trap_wall_state[i] >> 2;
    u8 k, d;
    u8 face_attr = phase ? BGPAL_CRACK : BGPAL_WALL;
    wait_vbl_done();
    for (k = 0; k < 2; ++k) {
        u8 fx = (u8)(x + face_dx[dir] * k);
        u8 fy = (u8)(y + face_dy[dir] * k);
        put_live(fx, fy, BGT_ARROW_TRAP, face_attr);
        if (phase == 1) continue;
        for (d = 1; d <= 2; ++d) {
            u8 px = (u8)(fx + in_dx[dir] * d);
            u8 py = (u8)(fy + in_dy[dir] * d);
            if (phase == 2) put_live(px, py, BGT_SPIKES, BGPAL_CRACK);
            else put_live(px, py, BGT_FLOOR, BGPAL_FLOOR);
        }
    }
}

static void trap_wall_tick(void) {
    u8 i;
    for (i = 0; i < trap_wall_count; ++i) {
        u8 phase = trap_wall_state[i] & 3;
        u8 limit = phase == 0 ? WALL_IDLE_FRAMES
            : phase == 1 ? WALL_WARN_FRAMES : WALL_OUT_FRAMES;
        if (++trap_wall_timer[i] < limit) continue;
        trap_wall_timer[i] = 0;
        phase = phase == 2 ? 0 : (u8)(phase + 1);
        trap_wall_state[i] = (u8)((trap_wall_state[i] & 0x0C) | phase);
        wall_paint(i, phase);
        if (phase == 1) sfx_play(SFX_TICK);
        else if (phase == 2) sfx_play(SFX_HIT);
        // One repaint a frame keeps a ripple from stalling the loop.
        return;
    }
}

// ---- Glare Sentries (#1377) ---------------------------------------------------

// A 2x2 dome needs the pit's 6x6 window of plain floor (a two-tile lane runs
// all round it, so it never cuts a route). It keeps six tiles from every
// door and ten from where the hero arrives, so a room never opens on a lock;
// two tiles from any monster or pickup (an enemy's spawn ring); four from
// a wall trap's face, whose spike bed would overwrite it; and ten from the
// other sentry.
static u8 sentry_site_ok(u8 x, u8 y) {
    u8 i, j, k;
    if (x < 4 || y < 4 || (u8)(x + 6) > world_w || (u8)(y + 6) > world_h)
        return 0;
    if (x == 8 || x == 10 || y == 8) return 0;
    for (j = (u8)(y - 2); j <= (u8)(y + 3); ++j)
        for (i = (u8)(x - 2); i <= (u8)(x + 3); ++i) {
            if (!plain_floor(tile_at(i, j))) return 0;
            if (law_cell(i, j)) return 0;
        }
    if (near_hero((u8)(x + 1), (u8)(y + 1), 10)) return 0;
    if (body_near((u8)(x - 2), (u8)(y - 2), (u8)(x + 3), (u8)(y + 3)))
        return 0;
    for (k = 0; k < trap_wall_count; ++k) {
        u8 ddx = trap_wall_x[k] > x ? (u8)(trap_wall_x[k] - x)
            : (u8)(x - trap_wall_x[k]);
        u8 ddy = trap_wall_y[k] > y ? (u8)(trap_wall_y[k] - y)
            : (u8)(y - trap_wall_y[k]);
        if ((u8)(ddx + ddy) < 5) return 0;
    }
    for (k = 0; k < trap_sentry_count; ++k) {
        u8 ddx = SENTRY_S->x[k] > x ? (u8)(SENTRY_S->x[k] - x)
            : (u8)(x - SENTRY_S->x[k]);
        u8 ddy = SENTRY_S->y[k] > y ? (u8)(SENTRY_S->y[k] - y)
            : (u8)(y - SENTRY_S->y[k]);
        if ((u8)(ddx + ddy) < 10) return 0;
    }
    return !door_near((i8)(x - 6), (i8)(y - 6), (i8)(x + 7), (i8)(y + 7));
}

// The Basilisk's blast art owns bank-1 OBJ 26..39 while one is in the room,
// and the sentry's eye lives at 37..39: no sentry in a Basilisk's room.
static u8 basilisk_here(void) {
    u8 i;
    for (i = 0; i < MAX_ENTITIES; ++i)
        if ((entities[i].flags & EF_ACTIVE) && entities[i].type == ENT_ENEMY
            && (entities[i].ai_data[0] == ENEMY_SUN_BASILISK
                || entities[i].ai_data[0] == ENEMY_NOX_BASILISK)) return 1;
    return 0;
}

static void place_sentries(u8 want, u8 seed) {
    u8 cols = (u8)((world_w - 8) >> 1); // even x from 4
    u8 rows = (u8)((world_h - 8) >> 1); // even y from 4
    u16 n, k, start;
    u8 step;
    if (world_w < 12 || world_h < 12 || basilisk_here()) return;
    n = (u16)cols * rows;
    start = (u16)(seed % n);
    step = (n % 7u) ? 7 : (n % 11u) ? 11 : 1;
    for (k = 0; k < n && trap_sentry_count < want; ++k) {
        u16 c = (u16)((start + k * step) % n);
        u8 x = (u8)(4 + ((c % cols) << 1));
        u8 y = (u8)(4 + ((c / cols) << 1));
        u8 s;
        if (!sentry_site_ok(x, y)) continue;
        s = trap_sentry_count;
        set_raw(x, y, BGT_SENTRY);
        set_raw((u8)(x + 1), y, BGT_SENTRY);
        set_raw(x, (u8)(y + 1), BGT_SENTRY);
        set_raw((u8)(x + 1), (u8)(y + 1), BGT_SENTRY);
        SENTRY_S->x[s] = x;
        SENTRY_S->y[s] = y;
        // A seeded starting heading; the two never sweep in step.
        SENTRY_S->head[s] = (u8)(seed + s * 128u);
        SENTRY_S->phase[s] = SENTRY_PHASE_SWEEP;
        SENTRY_S->timer[s] = 0;
        trap_sentry_count++;
    }
    if (trap_sentry_count) trap_sentry_load_art();
}

// ---- Room preparation --------------------------------------------------------

static u8 traps_allowed(void) {
    u8 local;
    // Only the scrolling 31x31 dungeon fields (every combat and objective
    // cell) host traps: trap_pit_flips flips the pit quarters there, and the
    // compact renderer (room_render.c, a full bank) has no pit attributes.
    if (!procgen_current_room_is_large
        || run_state.world_mode || RUN_ROOM_IS_TOWN(run_state.room_counter)
        || rush_active
        || procgen_current_room_is_boss || run_state.secret_pending
        || run_state_is_shop() || run_state_is_sanctuary()
        || run_state.bosses_beaten == 0
        || room_encounter_kind == ENCOUNTER_HUNT
        || room_stage_event_kind != STAGE_EVENT_NONE
        || room_puzzle_kind != PUZZLE_NONE
        || room_hidden_secret_kind != HIDDEN_SECRET_NONE
        || room_hidden_secret_restored
        || law_lock_has_altar) return 0;
    local = run_state_dungeon_local();
    // The relic cache is a reward room: no pit under the claim. A Warden's
    // court is an authored mini-boss fight: its dashes and volleys are tuned
    // for open floor, so no traps there either.
    return local != run_state_dungeon_entry_cell() && local >= 2
        && local != run_state_dungeon_cache_cell()
        && local != run_state.mission_warden_cell
        && local != run_state.mission_deep_warden_cell;
}

void trap_prepare_room(void) BANKED {
    u8 r, stage, pits = 0, walls = 0, sentries = 0;
    // A boss room never has traps, and its arena camera and Colossus parts
    // share the trap bytes (spawn_reach.h): write nothing there.
    if (procgen_current_room_is_boss) return;
    trap_pit_count = trap_wall_count = 0;
    trap_sentry_count = 0;
    TRAP_S->fall_grace = 0;
    trap_safe_x = player.x;
    trap_safe_y = player.y;
    // Cheap gates first: this runs on every room entry, seam streams too.
    if (run_state.world_mode || !run_state.bosses_beaten) return;
    stage = run_state.bosses_beaten > 8 ? 8 : run_state.bosses_beaten;
    r = trap_hash(0);
    // Dungeon 2 meets wall spikes alone in about a quarter of its rooms.
    // From Ember Depths on, two rooms in five carry a trap, pits or spikes,
    // and from Shadow Keep some rooms carry both.
    if (stage == 1) {
        if ((r & 3) == 0) walls = 2;
    } else if ((u8)(r % 5) < 2) {
        if (r & 0x20) pits = (u8)(1 + (stage >= 4) + (stage >= 7));
        else walls = (u8)(2 + (stage >= 4) + (stage >= 7));
        if (stage >= 5 && (r & 0x40)) {
            if (!pits) pits = 1;
            if (!walls) walls = 2;
        }
    }
    // Glare Sentries (#1377), rolled apart from the pits and spikes: from
    // Ember Depths on, three rooms in five roll one (two in one of those
    // three from the Golden Temple on); the room rules and open floor leave
    // fewer. None in the Frost Vault, whose ice already makes dodging a bolt
    // a skating lesson. trap_hash is linear (XOR and shifts), so any one of
    // its bits is the same fixed pattern of cells in every run, flipped at
    // most; a remainder by 5 is not, and varies the rooms with the seed.
    if (stage >= 2 && stage != 3) {
        u8 s = (u8)(trap_hash(8) % 5);
        if (s < 3) sentries = (u8)(1 + (stage >= 6 && s == 0));
    }
    if (!(u8)(pits | walls | sentries)) return;
    if (!traps_allowed()) return;
    world_w = (u8)(room_world_width >> 3);
    world_h = (u8)(room_world_height >> 3);
    if (pits) place_pits(pits, trap_hash(1));
    if (walls) place_walls(walls, trap_hash(2));
    if (sentries) place_sentries(sentries, trap_hash(9));
}

// ---- Falling -------------------------------------------------------------------

static u8 pit_under(ppos_t x, ppos_t y) {
    return room_tile_at_px(x + 8, y + 12) == BGT_PIT;
}

static void climb_out(u8 grace) {
    if (!pit_under(trap_safe_x, trap_safe_y)
        && room_player_position_clear(trap_safe_x, trap_safe_y)) {
        player.x = trap_safe_x;
        player.y = trap_safe_y;
    } else {
        room_stumble_off_hazard();
        trap_safe_x = player.x;
        trap_safe_y = player.y;
    }
    if (player.iframes < grace) player.iframes = grace;
    // A held direction would walk straight back in; for a moment the lip
    // just pushes the hero back to solid ground.
    TRAP_S->fall_grace = 60;
}

static u8 trap_pit_fall(void) {
    if (TRAP_HERO_CROSSES_PITS()) return 0;
    room_shake(2, 14);
    sfx_play(SFX_HURT);
    // Easy keeps falls recoverable while a heart remains, like its collapsing
    // floor: one heart, back to the last solid footing.
    if (RUN_IS_EASY() && player.hp > 2) {
        player.hp = (u8)(player.hp - 2);
        hud_redraw_hp();
        climb_out(60);
        return 0;
    }
    player.hp = 0;
    if (pickup_try_phoenix_revive()) {
        // The revive restores half the hearts and 120 i-frames; the hero
        // wakes on the last solid ground instead of at the bottom.
        climb_out(120);
        return 0;
    }
    return 1;
}

u8 trap_room_tick(u8 feet_tile) BANKED {
    // The Riftwild's set-piece fit maps share these scratch bytes and can
    // run after trap_prepare_room (seam streaming), leaving stray counts.
    // Traps never live in the Riftwild, so drop them there.
    if (run_state.world_mode) {
        trap_pit_count = trap_wall_count = 0;
        trap_sentry_count = 0;
        return 0;
    }
    if (trap_wall_count) trap_wall_tick();
    if (trap_sentry_count) trap_sentry_tick();
    if (feet_tile == BGT_PIT) {
        if (!TRAP_S->fall_grace) return trap_pit_fall();
        player.x = trap_safe_x;
        player.y = trap_safe_y;
    }
    if (TRAP_S->fall_grace) TRAP_S->fall_grace--;
    // The last solid footing: a save climbs back out here. Floor spikes
    // (including a wall trap's) never count as a place to land.
    if (feet_tile != BGT_SPIKES) {
        trap_safe_x = player.x;
        trap_safe_y = player.y;
    }
    return 0;
}

void trap_pit_flips(const u8 *tiles, u8 *attrs, u8 line, u8 column) BANKED {
    u8 i, rotate = column ? ROOM_BG_MAP_Y(0) : ROOM_BG_MAP_X(0);
    for (i = 0; i < 32; ++i) {
        u8 p = (u8)((i + rotate) & 31);
        if (tiles[p] == BGT_PIT)
            attrs[p] = column ? TRAP_PIT_ATTR(line, i)
                              : TRAP_PIT_ATTR(i, line);
    }
    // Sentry domes: only inside a dome's own 2x2, so tile 8 anywhere else
    // (a price tag's blank) keeps its own attribute.
    for (i = 0; i < trap_sentry_count; ++i) {
        u8 sx = SENTRY_S->x[i], sy = SENTRY_S->y[i], k;
        // This line's logical index along the dome's other axis.
        u8 lo = column ? sy : sx, at = column ? sx : sy;
        if ((u8)(line - at) > 1) continue;
        for (k = lo; k <= (u8)(lo + 1); ++k) {
            u8 p = (u8)((k + rotate) & 31);
            if (tiles[p] == BGT_SENTRY)
                attrs[p] = column ? SENTRY_ATTR(line, k) : SENTRY_ATTR(k, line);
        }
    }
}

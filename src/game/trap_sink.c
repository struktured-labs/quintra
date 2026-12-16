#pragma bank 46   // its own bank: 44 holds trap_hazards.c, trap_magma.c and
                  // the spike wheels, 45 the sentry and pit fields (#1371)
// The Rift Sink (#1380). A rune seal, 2x2 tiles, set into the floor of
// some Shadow Keep and later rooms. It runs on a beat:
//   rest   a dim seal, harmless to walk over          SINK_REST_PASSES
//   warn   it pulses bright with a tick: the warning  SINK_WARN_PASSES
//   pull   it opens into a whirlpool and draws the hero toward its centre;
//          the centre costs a heart and flings the hero clear
//                                                      SINK_PULL_PASSES
// The pull always loses to walking: it moves the hero half as fast as the
// hero's own walking rate on each axis (effective SPD, halved again under
// Slow, whose input mask halves the walk), and never during a dash, Stop or
// i-frames (a hit, a knockback, the fling). It reaches
// SINK_PULL_TILES from the centre, and the seal sits further than that from
// every door and from where the hero arrives.
//
// Placement comes from the run seed and the dungeon cell (trap_seed with
// TRAP_SALT_SINK_*), after the room's terrain, without touching procgen's
// RNG stream. The site also keeps clear of where the hero arrives and of
// the live enemies, as magma swells do, so a Continue (same door, same
// spawns) rebuilds the same seal; a revisit through another door or after
// the room is cleared can place it elsewhere or not at all.
//
// Tiles: BGT_SINK..BGT_SINK+3 (see tiles.h), four bank-1 tiles drawn in the
// stage's crystal palette. trap_sink.c uploads a frame of art to them when
// the seal changes look; trap_pit_flips (trap_hazards.c) gives the ids their
// attribute as tiles_area.c streams rows and columns in.

#include <gb/gb.h>
#include <gb/cgb.h>

#include "audio/sfx.h"
#include "core/types.h"
#include "game/combat.h"
#include "game/entity.h"
#include "game/kite_room.h"
#include "game/pickup.h"
#include "game/player.h"
#include "game/procgen.h"
#include "game/rime_room.h"
#include "game/room.h"
#include "game/run_state.h"
#include "game/status.h"
#include "game/trap_hazards.h"
#include "game/trap_magma.h"
#include "game/trap_sink.h"
#include "render/hud.h"
#include "render/tiles.h"
#include "stages.h"

#include "game/trap_sink_art.h"

trap_sink_t trap_sink;

#define FROST_STAGE 3   // Frost Vault's stage index (content/src/stages.rs)

// World size in tiles.
#define sink_w ((u8)(room_world_width >> 3))
#define sink_h ((u8)(room_world_height >> 3))

static u8 tile_at(u8 x, u8 y) {
    return room_tile_at_px((i16)x << 3, (i16)y << 3);
}

static void set_raw(u8 x, u8 y, u8 tile) {
    if (y < ROOM_H) {
        if (x < ROOM_W) room_tilemap[y][x] = tile;
        else room_world_extension[y][x - ROOM_W] = tile;
    } else room_world_bottom[y - ROOM_H][x] = tile;
}

static u8 plain_floor(u8 t) {
    return t == BGT_FLOOR || t == BGT_FLOOR2 || t == BGT_FLOOR3;
}

// ---- Art -------------------------------------------------------------------

static void upload(const u8 *art) {
    VBK_REG = 1;
    set_bkg_data(BGT_SINK, BGT_SINK_COUNT, art);
    VBK_REG = 0;
}

// The look for the current phase and pass. Frames flip every
// SINK_FRAME_PASSES (8): the warning between rest and pulse, the pull
// through four quarter turns of the whirlpool.
static const u8 *frame_art(void) {
    u8 f = (u8)(trap_sink.timer >> 3);
    if (trap_sink.phase == SINK_WARN)
        return (f & 1) ? sink_pulse_art : sink_rest_art;
    if (trap_sink.phase == SINK_PULL)
        return sink_swirl_art[(u8)(~f) & 3];
    return sink_rest_art;
}

// ---- Placement -------------------------------------------------------------

// Ambient Law architecture rewrites these cells when its altar turns.
static u8 law_cell(u8 x, u8 y) {
    return (y >= 3 && y <= 7 && x >= 19) || (x >= 24 && x <= 28 && y >= 22);
}

static u8 door_near(i8 x0, i8 y0, i8 x1, i8 y1) {
    i8 x, y;
    if (x0 < 0) x0 = 0;
    if (y0 < 0) y0 = 0;
    if (x1 >= (i8)sink_w) x1 = (i8)(sink_w - 1);
    if (y1 >= (i8)sink_h) y1 = (i8)(sink_h - 1);
    for (y = y0; y <= y1; ++y)
        for (x = x0; x <= x1; ++x) {
            u8 t = tile_at((u8)x, (u8)y);
            if (t == BGT_DOOR) return 1;
            if (t == BGT_PILLAR && (x == 0 || y == 0
                || x == (i8)(sink_w - 1) || y == (i8)(sink_h - 1))) return 1;
        }
    return 0;
}

// Any live enemy whose 16x16 box touches tiles x0..x1, y0..y1.
static u8 enemy_near(u8 x0, u8 y0, u8 x1, u8 y1) {
    u8 i;
    i16 l = (i16)x0 << 3, t = (i16)y0 << 3;
    i16 r = ((i16)x1 << 3) + 8, b = ((i16)y1 << 3) + 8;
    for (i = 0; i < MAX_ENTITIES; ++i) {
        i16 ex, ey;
        if (!(entities[i].flags & EF_ACTIVE)
            || entities[i].type != ENT_ENEMY) continue;
        ex = FIX8_TO_INT(entities[i].x);
        ey = FIX8_TO_INT(entities[i].y);
        if (ex + 16 > l && ex < r && ey + 16 > t && ey < b) return 1;
    }
    return 0;
}

// The seal at (x,y) covers x..x+1, y..y+1. It needs a ring of plain floor a
// tile wide, stays off the door-to-door cross lanes (columns 9-10, rows
// 8-9) and the Law cells, keeps the pull's reach plus a tile from every
// door, and two tiles more than that from where the hero stands, and no
// enemy may start within two tiles of it.
#define SINK_DOOR_GAP ((i8)(SINK_PULL_TILES + 1))
#define SINK_HERO_GAP ((u8)(SINK_PULL_TILES + 3))
static u8 site_ok(u8 x, u8 y) {
    u8 i, j, hx, hy;
    u8 x1 = (u8)(x + 1), y1 = (u8)(y + 1);
    if (x < 3 || y < 3 || (u8)(x1 + 4) > sink_w || (u8)(y1 + 4) > sink_h)
        return 0;
    if (x <= 10 && x1 >= 9) return 0;
    if (y <= 9 && y1 >= 8) return 0;
    for (j = (u8)(y - 1); j <= (u8)(y1 + 1); ++j)
        for (i = (u8)(x - 1); i <= (u8)(x1 + 1); ++i) {
            if (!plain_floor(tile_at(i, j))) return 0;
            if (procgen_current_room_is_large && law_cell(i, j)) return 0;
        }
    hx = (u8)((player.x + 8) >> 3);
    hy = (u8)((player.y + 12) >> 3);
    if ((u8)(hx + SINK_HERO_GAP) >= x && hx <= (u8)(x1 + SINK_HERO_GAP)
        && (u8)(hy + SINK_HERO_GAP) >= y && hy <= (u8)(y1 + SINK_HERO_GAP))
        return 0;
    if (enemy_near((u8)(x - 2), (u8)(y - 2), (u8)(x1 + 2), (u8)(y1 + 2)))
        return 0;
    return !door_near((i8)(x - SINK_DOOR_GAP), (i8)(y - SINK_DOOR_GAP),
                      (i8)(x1 + SINK_DOOR_GAP), (i8)(y1 + SINK_DOOR_GAP));
}

// Even columns and rows from 4, visited from a seeded start with a prime
// stride, so every candidate is tried once.
static void place(u8 seed) {
    u8 cols = (u8)((sink_w - 8) >> 1);
    u8 rows = (u8)((sink_h - 8) >> 1);
    u16 n, k, start;
    u8 step;
    if (sink_w < 14 || sink_h < 14) return;
    n = (u16)cols * rows;
    start = (u16)(seed % n);
    step = (n % 7u) ? 7 : (n % 11u) ? 11 : 1;
    for (k = 0; k < n; ++k) {
        u16 c = (u16)((start + k * step) % n);
        u8 x = (u8)(4 + ((c % cols) << 1));
        u8 y = (u8)(4 + ((c / cols) << 1));
        if (!site_ok(x, y)) continue;
        set_raw(x, y, BGT_SINK);
        set_raw((u8)(x + 1), y, (u8)(BGT_SINK + 1));
        set_raw(x, (u8)(y + 1), (u8)(BGT_SINK + 2));
        set_raw((u8)(x + 1), (u8)(y + 1), (u8)(BGT_SINK + 3));
        trap_sink.x = (u8)(x + 1);
        trap_sink.y = y;
        return;
    }
}

static u8 sink_allowed(void) {
    u8 local;
    if (!trap_room_allowed()) return 0;
    // One floor hazard a room: a pull that drags the hero across a pit or
    // into lava would not be fair.
    if (magma_count || trap_pit_count) return 0;
    local = run_state_dungeon_local();
    // The stage pockets and the Kite Kennel own their floors.
    return local != rime_cell && local != kite_cell;
}

static void sink_prepare(void) {
    u8 r;
    trap_sink.x = 0;
    if (run_state.world_mode || procgen_current_room_is_boss
        || run_state.bosses_beaten < 5) return;
    // Shadow Keep (stage index 5) on, and the post-win descent, which wraps
    // the nine stages; never the Frost Vault's floor. Three rooms in seven
    // roll; the trap rules rule out about half, and the seal's site rules
    // (the pull's reach kept from doors and the arrival) most of the rest:
    // about one late room in thirteen has a seal. trap_seed's low bits
    // ignore the stage, so the roll takes a modulo, which mixes them all.
    if ((u8)(run_state.bosses_beaten % N_STAGES) == FROST_STAGE) return;
    r = trap_seed(TRAP_SALT_SINK_ROLL);
    if ((u8)(r % 7) >= 3) return;
    if (!sink_allowed()) return;
    place(trap_seed(TRAP_SALT_SINK_PLACE));
    if (!trap_sink.x) return;
    trap_sink.phase = SINK_REST;
    trap_sink.timer = SINK_FIRST_PASSES;
    trap_sink.acc = 0;
    upload(sink_rest_art);
}

// The timed floor hazards, in order: magma swells first, so the seal can
// stay out of a room that has them. One far call from stage_event.c, whose
// bank (9) is at its floor.
void trap_floor_prepare(void) BANKED {
    trap_magma_prepare();
    sink_prepare();
}

// ---- The beat ----------------------------------------------------------------

// Push the hero up to 12 px away from the centre, a pixel at a time
// through the involuntary-push collision (#899: never out of a door).
static void fling(i8 kx, i8 ky) {
    u8 n;
    for (n = 0; n < 12; ++n) {
        i16 nx = (i16)(player.x + kx);
        i16 ny = (i16)(player.y + ky);
        if (!room_player_push_clear(nx, ny)) break;
        player.x = (ppos_t)nx;
        player.y = (ppos_t)ny;
    }
}

static u8 hurt(i8 kx, i8 ky) {
    room_shake(1, 8);
    sfx_play(SFX_HURT);
    g_hitstop = 2;
    if (player.hp > 2) {
        player.hp = (u8)(player.hp - 2);
        player.iframes = 50;
        fling(kx, ky);
        hud_redraw_hp();
        return 0;
    }
    player.hp = 0;
    if (pickup_try_phoenix_revive()) {
        fling(kx, ky);
        return 0;
    }
    return 1;
}

static i8 sign16(i16 v) {
    return v > 0 ? 1 : v < 0 ? -1 : 0;
}

static u8 pull(void) {
    i16 dx, dy;
    u8 adx, ady, spd;
    // A hit, a knockback, the fling and a dash all carry i-frames or the
    // dash timer: the seal lets go for them. Stop takes the D-pad away, so
    // it lets go then too.
    if (player.iframes || room_dash_timer
        || player_status_kind == QSTATUS_STOP) return 0;
    // From the feet to the centre of the seal.
    dx = (i16)((((u16)trap_sink.x - 1) << 3) + 8) - (i16)(player.x + 8);
    dy = (i16)(((u16)trap_sink.y << 3) + 8) - (i16)(player.y + 12);
    adx = (u8)(dx < 0 ? (dx < -120 ? 120 : -dx) : (dx > 120 ? 120 : dx));
    ady = (u8)(dy < 0 ? (dy < -120 ? 120 : -dy) : (dy > 120 ? 120 : dy));
    if (adx > (u8)(SINK_PULL_TILES * 8) || ady > (u8)(SINK_PULL_TILES * 8)) {
        trap_sink.acc = 0;
        return 0;
    }
    if (adx <= SINK_CORE_PX && ady <= SINK_CORE_PX) {
        // Fling away from the centre: down when dead on it.
        i8 kx = (i8)-sign16(dx), ky = (i8)-sign16(dy);
        if (!kx && !ky) ky = 1;
        return hurt(kx, ky);
    }
    spd = STATUS_PLAYER_SPD_MODIFIED()
        ? status_player_effective_stat(QSTATUS_STAT_SPD) : player.spd;
    // Slow masks the D-pad on every other frame (status_player_filter_input),
    // halving the walk without touching SPD: halve the pull to match.
    if (player_status_kind == QSTATUS_SLOW) spd = (u8)(spd >> 1);
    trap_sink.acc = (u8)(trap_sink.acc + spd);
    if (trap_sink.acc < SINK_PULL_ACC) return 0;
    trap_sink.acc = (u8)(trap_sink.acc - SINK_PULL_ACC);
    if (adx > 1) {
        i16 nx = (i16)(player.x + sign16(dx));
        if (room_player_push_clear(nx, (i16)player.y)) player.x = (ppos_t)nx;
    }
    if (ady > 1) {
        i16 ny = (i16)(player.y + sign16(dy));
        if (room_player_push_clear((i16)player.x, ny)) player.y = (ppos_t)ny;
    }
    return 0;
}

u8 trap_sink_tick(void) BANKED {
    // Never in the Riftwild or a boss room (prepare never places one there;
    // this guards a seal left by a path that skipped the build).
    if (run_state.world_mode || procgen_current_room_is_boss) {
        trap_sink.x = 0;
        return 0;
    }
    if (--trap_sink.timer == 0) {
        if (trap_sink.phase == SINK_REST) {
            trap_sink.phase = SINK_WARN;
            trap_sink.timer = SINK_WARN_PASSES;
            sfx_play(SFX_TICK);
        } else if (trap_sink.phase == SINK_WARN) {
            trap_sink.phase = SINK_PULL;
            trap_sink.timer = SINK_PULL_PASSES;
            trap_sink.acc = 0;
            sfx_play(SFX_PORTAL);
        } else {
            trap_sink.phase = SINK_REST;
            trap_sink.timer = SINK_REST_PASSES;
        }
        upload(frame_art());
    } else if (trap_sink.phase != SINK_REST && (trap_sink.timer & 7) == 0) {
        upload(frame_art());
        // The warning ticks each time the seal flares.
        if (trap_sink.phase == SINK_WARN && ((trap_sink.timer >> 3) & 1))
            sfx_play(SFX_TICK);
    }
    if (trap_sink.phase == SINK_PULL) return pull();
    return 0;
}

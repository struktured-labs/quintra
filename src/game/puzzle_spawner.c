#pragma bank 43
// Banks 1-31 are full; new files live in bank 32 and up.
//
// Puzzle-room spawn sources (#1280). Clearing a puzzle room first used to
// make its puzzle free: nothing came back while the hero worked it. An
// unsolved Trial or Waystone puzzle room (push seal, rune sequence, Sun
// Lattice; a Prism chamber's burrows are in prism_spawner.c) can now hold
// one or two spawn sources: a burrow tile of its
// own (#1337, BGT_SPAWN_LIVE), solid to bodies and unkillable (it is not a
// BGT_CRYSTAL, so no shot or bomb shatters it; shots pass over it), drawn
// in the door palette from VRAM bank 1. While the puzzle is unsolved each one sends a
// stage enemy every so often, as long as fewer than the stage's cap are
// alive (the room's own bodies count). Every spawn is told twice (a muzzle
// flash and a tick) and lands beside its crystal, never within 28 px of the
// hero. The moment the puzzle solves, the sources seal to a walkable
// dormant tile (BGT_SPAWN_DORMANT, floor palette) and no more come; the bodies already out stay. A solved room is entered with
// room_puzzle_locked clear, so it gets no crystals at all. Spawned bodies
// drop at most a coin, so the source cannot be farmed.
//
// Placement draws no rng: it follows the run seed, the dungeon cell and the
// stage, and the room as it is prepared (the hero's entry tile, pickups and
// the bodies' spawn tiles, #1633), so the procgen RNG order is untouched. The rates live in stat_curve.h, beside the
// #1268 enemy curve they ramp with.

#include <gb/gb.h>

#include "audio/sfx.h"
#include "core/rng.h"
#include "core/types.h"
#include "game/antidote.h"
#include "game/dungeon_director.h"
#include "game/enemy_ai.h"
#include "game/enemy_curve.h"
#include "game/entity.h"
#include "game/pickup.h"
#include "game/player.h"
#include "game/puzzle.h"
#include "game/puzzle_spawner.h"
#include "game/room.h"
#include "game/run_state.h"
#include "game/spawn_reach.h"
#include "game/stat_curve.h"
#include "game/sun_lattice.h"
#include "generated/enemies.h"
#include "render/tiles.h"

#include "game/puzzle_spawner_art.inc"

u8 puzzle_spawner_state;
u8 puzzle_spawner_clock;

#define SPAWN_TELL   10   // 4-frame steps of warning before a body lands
#define SPAWN_RETRY   8   // no clear cell beside the crystal: try again
#define SPAWN_CLEAR  28   // px a body keeps from the hero, each axis

// 0 one screen, 1 a 31x31 court, 2 neither (no spawner).
static u8 layout(void) {
    if (room_world_width == (u8)(ROOM_W * 8)
        && room_world_height == (u8)(ROOM_H * 8)) return 0;
    if (room_world_width == (u8)ROOM_WIDE_W_PX
        && room_world_height == (u8)(ROOM_WIDE_H_TILES * 8)) return 1;
    return 2;
}

// Candidate crystal cells. A crystal must be reachable: one in a sealed
// pocket bred bodies nobody could reach (the stage-4 court contract stalled
// on them for 6,000-8,000 frames).
// One screen: two tiles in from the walls, clear of the door lanes
// (columns 8-11, rows 7-9); reachability is the hero's flood (below).
// A 31x31 court: its compact 20x17 plane holds the puzzle, so the cells sit
// in the outer strips, each with its 5x5 floor apron touching a cardinal
// lane (columns 9-10, rows 8-9), which room_generate_dungeon_court carves
// end to end, last, from door to door: reachable by construction.
static const u8 site_x[2][8] = {
    { 3, 16, 3, 16, 6, 13, 6, 13 },
    { 24, 12, 27, 7, 24, 12, 27, 7 },
};
static const u8 site_y[2][8] = {
    { 3, 3, 13, 13, 4, 4, 12, 12 },
    { 6, 22, 11, 26, 11, 26, 6, 22 },
};

static u8 sx(u8 c) { return site_x[layout()][c]; }
static u8 sy(u8 c) { return site_y[layout()][c]; }

// The court's three stores, as room_dungeon_world.c keeps them.
static u8 tile_get(u8 x, u8 y) {
    if (y < ROOM_H)
        return (x < ROOM_W) ? room_tilemap[y][x]
            : room_world_extension[y][x - ROOM_W];
    return room_world_bottom[y - ROOM_H][x];
}

static void tile_set(u8 x, u8 y, u8 tile) {
    if (y < ROOM_H) {
        if (x < ROOM_W) room_tilemap[y][x] = tile;
        else room_world_extension[y][x - ROOM_W] = tile;
    } else room_world_bottom[y - ROOM_H][x] = tile;
}

static u8 stage_index(void) {
    u8 s = run_state.bosses_beaten;
    return (s > 8) ? 8 : s;
}

// The stage's period in 4-frame steps (Easy: half again) and alive cap
// (Easy: one fewer).
static u8 period_steps(void) {
    static const u16 period[9] = SPAWNER_PERIOD;
    u16 f = period[stage_index()];
    if (RUN_IS_EASY()) f = (u16)(f + (f >> 1));
    f >>= 2;
    return (f > 127) ? 127 : (u8)f;     // bit 7 of the clock is the turn
}

static u8 alive_cap(void) {
    static const u8 cap[9] = SPAWNER_CAP;
    u8 c = cap[stage_index()];
    return (RUN_IS_EASY() && c > 1) ? (u8)(c - 1) : c;
}

static u8 puzzle_open(void) {
    u8 k = room_puzzle_kind;
    return room_puzzle_locked
        && (k == PUZZLE_PUSH_SEAL || k == PUZZLE_RUNE_SEQUENCE
            || k == PUZZLE_SUN_LATTICE);
}

static u8 mix(u8 salt) {
    u32 s = run_state.run_seed;
    u8 h = (u8)(salt ^ (u8)s ^ (u8)(s >> 8) ^ (u8)(s >> 16) ^ (u8)(s >> 24));
    h = (u8)(h * 29 + run_state_dungeon_cell());
    h = (u8)((h ^ (u8)(h >> 3)) * 13 + run_state.bosses_beaten * 51);
    return (u8)(h ^ (h >> 4));
}

static u8 plain_floor(u8 t) {
    t &= 0x7F;                          // the reachability mark
    return t == BGT_FLOOR || t == BGT_FLOOR2 || t == BGT_FLOOR3
        || t == BGT_RUBBLE;
}

static u8 near(u8 a, u8 b, u8 r) {
    return (u8)(a > b ? a - b : b - a) < r;
}

// A crystal needs a 5x5 apron of plain floor (so it never sits on or beside
// a plate, socket, cairn, lattice or prism cell or a pillar),
// 6 tiles from the hero and 4 from any pickup, and off the tiles each body's
// own step test reads (#1633). A crystal is not walkable, and a body standing
// on one can be pinned: a 1 px step keeps most of the tiles it stood on. A
// door entry's procgen_repair_enemy_spawns moves such a body afterwards, but
// a foyer warp (room_apply_foyer_warp, the Vault Hand carry) runs no repair,
// and a note crawler (#1629) froze that way. The tiles are those of
// enemy_spawn_position_clear's rule:
//  - a ground body (ground_navigation_enemy, enemy_ai.c): the hero's feet
//    probes, x+2..x+13 by y+8..y+15 (room_player_position_clear);
//  - any other walker: its corners, x+1..x+ext by y+1..y+ext, ext 14 on a
//    wide axis (6 otherwise) and 14 for the Flutterbat.
// Only those tiles: beside them a body can still step away, and the guard
// packs stand that close on the court lanes, so a wider berth would cost a
// Trial its sources. A Basilisk's 32x32 drift rule (basilisk_body_clear) is
// wider than its feet box and not covered here.
static u8 body_on(u8 x, u8 y, const entity_t *e) {
    u8 px = (u8)FIX8_TO_INT(e->x), py = (u8)FIX8_TO_INT(e->y);
    u8 id = e->ai_data[0], x0, x1, y0, y1;
    if (id == ENEMY_BLUE_CRAWLER || id == ENEMY_HORNET
        || id == ENEMY_SKELETON || id == ENEMY_GLOAM_LEECH
        || id == ENEMY_RIFT_CANTOR || id >= ENEMY_FACET_RAM) {
        x0 = (u8)(px + 2); x1 = (u8)(px + 13);
        y0 = (u8)(py + 8); y1 = (u8)(py + 15);
    } else {
        u8 ext_x = ((e->hitbox >> 4) >= 10) ? 14 : 6;
        u8 ext_y = ((e->hitbox & 0x0F) >= 10) ? 14 : 6;
        if (id == ENEMY_FLUTTERBAT) ext_x = ext_y = 14;
        x0 = (u8)(px + 1); x1 = (u8)(px + ext_x);
        y0 = (u8)(py + 1); y1 = (u8)(py + ext_y);
    }
    x0 >>= 3; y0 >>= 3;
    return (u8)(x - x0) <= (u8)((u8)(x1 >> 3) - x0)
        && (u8)(y - y0) <= (u8)((u8)(y1 >> 3) - y0);
}

static u8 site_ok(u8 x, u8 y) {
    u8 dx, dy, i;
    u8 hx = (u8)((player.x + 8) >> 3), hy = (u8)((player.y + 12) >> 3);
    for (dy = 0; dy < 5; ++dy)
        for (dx = 0; dx < 5; ++dx)
            if (!plain_floor(tile_get((u8)(x + dx - 2), (u8)(y + dy - 2))))
                return 0;
    if (near(x, hx, 6) && near(y, hy, 6)) return 0;
    for (i = 0; i < MAX_ENTITIES; ++i) {
        entity_t *e = &entities[i];
        u8 ex, ey;
        if (!(e->flags & EF_ACTIVE)) continue;
        if (e->type == ENT_ENEMY) {
            if (body_on(x, y, e)) return 0;
            continue;
        }
        if (e->type != ENT_PICKUP) continue;
        ex = (u8)((FIX8_TO_INT(e->x) + 8) >> 3);
        ey = (u8)((FIX8_TO_INT(e->y) + 8) >> 3);
        if (near(x, ex, 4) && near(y, ey, 4)) return 0;
    }
    return 1;
}

// A crystal is solid, so it must never stand where the puzzle needs room.
// Sun Lattice beams run along rows and columns and turn only at fixtures,
// so every beam cell shares a row or a column with a fixture: a crystal on
// none of them cannot cut a beam. A Push Seal is proven solvable from any
// tile of its cleared apron (prepare_push, quintra-procgen push_seal.rs),
// the box round the crate and the socket plus 3-4 tiles: a crystal outside
// that box, with a tile to spare, leaves the proof intact. Rune plates and
// Prism chambers are only walked, and the 5x5 floor apron round a single
// tile always leaves a way past it.
static u8 mechanism_clear(u8 x, u8 y) {
    u8 i, bx = 0xFF, by = 0, lo, hi;
    if (room_puzzle_kind == PUZZLE_SUN_LATTICE) {
        for (i = 0; i < sl_n; ++i)
            if (x == sl_x[i] || y == sl_y[i]) return 0;
    } else if (room_puzzle_kind == PUZZLE_PUSH_SEAL) {
        for (by = 0; by < ROOM_H && bx == 0xFF; ++by)
            for (i = 0; i < ROOM_W; ++i)
                if ((room_tilemap[by][i] & 0x7F) == BGT_BLOCK) { bx = i; break; }
        if (bx == 0xFF) return 0;
        by--;
        lo = (bx < room_socket_x) ? bx : room_socket_x;
        hi = (bx > room_socket_x) ? bx : room_socket_x;
        if ((u8)(x + 5) >= lo && x <= (u8)(hi + 6)) {
            lo = (by < room_socket_y) ? by : room_socket_y;
            hi = (by > room_socket_y) ? by : room_socket_y;
            if ((u8)(y + 5) >= lo && y <= (u8)(hi + 6)) return 0;
        }
    }
    return 1;
}

// The hero's body can reach a body cell beside the crystal (the flood's
// mark sits on a 2x2 origin; all four sides lie in the crystal's floor
// apron, so one marked side means every side its bodies land on is
// reachable too). A court's cells are reachable by construction (above).
#define MARKED(x, y) (room_tilemap[(y)][(x)] & 0x80)
static u8 reachable(u8 x, u8 y) {
    if (layout()) return 1;
    return MARKED((u8)(x + 1), y) || MARKED((u8)(x - 2), y)
        || MARKED(x, (u8)(y + 1)) || MARKED(x, (u8)(y - 2));
}

// The two source tiles, dormant then live, into VRAM bank 1 (tiles.h lists
// why 123/124 are free there). Safe with the LCD on, as the rune plates'
// upload during a slide is.
static void load_art(void) {
    VBK_REG = 1;
    set_bkg_data(BGT_SPAWN_DORMANT, 2, spawn_source_art);
    VBK_REG = 0;
}

void puzzle_spawner_resume_art(void) BANKED {
    u8 c, t;
    // The sanctum skips the puzzle pass and keeps the last room's layout
    // fields, and its art may use bank-1 tiles: never upload there.
    if (run_state.world_mode
        || ((run_state.dungeon_puzzles & RUN_HEXA_SANCTUM_BIT)
            && run_state.bosses_beaten == BOSSES_TO_WIN)
        || layout() > 1) return;
    if (room_puzzle_kind == PUZZLE_PRISM_TOGGLE) {
        load_art();
        prism_art_load();
        return;
    }
    for (c = 0; c < 8; ++c) {
        t = (u8)(tile_get(sx(c), sy(c)) & 0x7F);
        if (t == BGT_SPAWN_LIVE || t == BGT_SPAWN_DORMANT) {
            load_art();
            return;
        }
    }
}

void puzzle_spawner_prepare(void) BANKED {
    static const u8 odds[9] = SPAWNER_ODDS16;
    static const u8 sources[9] = SPAWNER_SOURCES;
    u8 s, i, n = 0, want, start, first = 0;
    puzzle_spawner_state = 0;
    if (run_state.world_mode || layout() > 1) return;
    if (room_puzzle_kind == PUZZLE_PRISM_TOGGLE) {
        puzzle_spawner_resume_art();
        if (room_puzzle_locked) prism_spawner_prepare();
        return;
    }
    if (!puzzle_open()) return;
    s = stage_index();
    if ((u8)(mix(0x5A) & 15) >= odds[s]) return;
    want = sources[s];
    start = (u8)(mix(0xC3) & 7);
    mark_enemy_spawn_reachable();
    for (i = 0; i < 8 && n < want; ++i) {
        u8 c = (u8)((start + i) & 7);
        u8 x = sx(c), y = sy(c);
        if (!site_ok(x, y) || !mechanism_clear(x, y) || !reachable(x, y))
            continue;
        if (n && near(x, sx(first), 8) && near(y, sy(first), 8)) continue;
        if (n) puzzle_spawner_state |= (u8)(c << 3);
        else { puzzle_spawner_state |= c; first = c; }
        n++;
        tile_set(x, y, BGT_SPAWN_LIVE);
    }
    clear_spawn_reachable();
    if (!n) { puzzle_spawner_state = 0; return; }
    load_art();
    puzzle_spawner_state |= (u8)(n << 6);
    // The first body comes after half a period: time to read the room.
    puzzle_spawner_clock = (u8)(period_steps() >> 1);
}

// The whole court fits the 32x32 BG map (law_lock.c writes it the same way).
static void put_tile(u8 x, u8 y, u8 tile, u8 attr) {
    tile_set(x, y, tile);
    wait_vbl_done();
    VBK_REG = 0;
    set_bkg_tiles(ROOM_BG_MAP_X(x), ROOM_BG_MAP_Y(y), 1, 1, &tile);
    VBK_REG = 1;
    set_bkg_tiles(ROOM_BG_MAP_X(x), ROOM_BG_MAP_Y(y), 1, 1, &attr);
    VBK_REG = 0;
}

void puzzle_spawner_seal(u8 x, u8 y) BANKED {
    put_tile(x, y, BGT_SPAWN_DORMANT, BGA_SPAWN_DORMANT);
    (void)fx_spawn(SPR_FX_IMPACT, 2, (i16)x << 3, (i16)y << 3, 14);
}

// The puzzle solved: the sources seal and the room is quiet.
static void go_dormant(void) {
    u8 i, n = PUZZLE_SPAWNER_N();
    for (i = 0; i < n; ++i) {
        u8 c = PUZZLE_SPAWNER_SITE(i);
        puzzle_spawner_seal(sx(c), sy(c));
    }
    puzzle_spawner_state = 0;
}

// A species a crystal may send: the director's own fill rule (no ring
// casters, summoners, wardens or lane-13 odd bodies).
static u8 spawnable(u8 id) {
    return id < ENEMY_LEYBEAM
        && id != ENEMY_RIFT_CANTOR && id != ENEMY_RIFT_WARDEN
        && id != ENEMY_VAULT_HAND && id != ENEMY_DREAD_BELL
        && id != ENEMY_VEIL_MAGUS && id != ENEMY_BANE_BRUTE
        && id != ENEMY_RUNE_LANTERN;
}

static u8 cell_clear(i16 tx, i16 ty) {
    u8 i;
    i16 px = tx << 3, py = ty << 3;
    i16 dx = px - (i16)player.x, dy = py - (i16)player.y;
    if (tx < 1 || ty < 1 || px + 24 > (i16)room_world_width
        || py + 24 > (i16)room_world_height) return 0;
    if (dx < 0) dx = -dx;
    if (dy < 0) dy = -dy;
    if (dx < SPAWN_CLEAR && dy < SPAWN_CLEAR) return 0;
    for (i = 0; i < MAX_ENTITIES; ++i) {
        entity_t *o = &entities[i];
        i16 ox, oy;
        if (o->type != ENT_ENEMY || !(o->flags & EF_ACTIVE)) continue;
        ox = FIX8_TO_INT(o->x);
        oy = FIX8_TO_INT(o->y);
        if (px < ox + 16 && px + 16 > ox && py < oy + 16 && py + 16 > oy)
            return 0;
    }
    return room_tile_walkable(room_tile_at_px(px + 1, py + 1))
        && room_tile_walkable(room_tile_at_px(px + 14, py + 1))
        && room_tile_walkable(room_tile_at_px(px + 1, py + 14))
        && room_tile_walkable(room_tile_at_px(px + 14, py + 14));
}

// The eight 16x16 cells that touch the crystal tile.
static const i8 beside_x[8] = { 1, -2, 0, 0, 1, -2, 1, -2 };
static const i8 beside_y[8] = { 0, 0, 1, -2, 1, -2, -2, 1 };

// The source that tells and sends the next body: with two, they take turns,
// kept in bit 7 of the clock (no state byte to spare).
#define CLOCK_TURN 0x80
#define CLOCK_STEPS() ((u8)(puzzle_spawner_clock & 0x7F))

static u8 next_source(void) {
    return (PUZZLE_SPAWNER_N() > 1 && (puzzle_spawner_clock & CLOCK_TURN))
        ? 1 : 0;
}

u8 puzzle_spawner_send(u8 x, u8 y, u8 dry) BANKED {
    u8 i, id = 0xFF, idx, turn = rng_next_u8();
    for (i = 0; i < 4; ++i) {
        u8 pick = dungeon_director_pick_stage_enemy(run_state.bosses_beaten);
        if (spawnable(pick)) { id = pick; break; }
    }
    if (id == 0xFF) return 0;
    for (i = 0; i < 8; ++i) {
        u8 k = (u8)((turn + i) & 7);
        i16 tx = (i16)x + beside_x[k];
        i16 ty = (i16)y + beside_y[k];
        if (!cell_clear(tx, ty)) continue;
        if (dry) return 1;
        idx = enemy_spawn(id, (u8)tx, (u8)ty);
        if (idx == 0xFF) return 0;
        // The stage's own curve, without the room-body depth bonus: an
        // endless source stays a little softer than the room's guards.
        entities[idx].hp = enemy_curve_hp(entities[idx].hp);
        entities[idx].x_frac = PUZZLE_SPAWN_TAG;
        (void)fx_spawn(SPR_FX_IMPACT, 0x06, (i16)tx << 3, (i16)ty << 3, 18);
        return 1;
    }
    return 0;
}

void puzzle_spawner_tick(void) BANKED {
    u8 i, alive = 0;
    if (!puzzle_spawner_state) return;
    if (room_puzzle_kind == PUZZLE_PRISM_TOGGLE) { prism_spawner_tick(); return; }
    if (!puzzle_open()) { go_dormant(); return; }
    for (i = 0; i < MAX_ENTITIES; ++i) {
        entity_t *e = &entities[i];
        if ((e->flags & EF_ACTIVE) && e->type == ENT_ENEMY
            && !ENEMY_IS_CLEAR_HAZARD(e)) alive++;
    }
    if (alive >= alive_cap() || entity_enemy_count >= 10) {
        // Full: wait with the next body untold.
        if (CLOCK_STEPS() <= SPAWN_TELL)
            puzzle_spawner_clock = (u8)((puzzle_spawner_clock & CLOCK_TURN)
                | (SPAWN_TELL + 1));
        return;
    }
    if ((u8)sys_time & 3) return;      // the clock steps every 4th frame
    if (CLOCK_STEPS()) {
        puzzle_spawner_clock--;
        if (CLOCK_STEPS() == SPAWN_TELL
            || CLOCK_STEPS() == (SPAWN_TELL >> 1)) {
            u8 c = PUZZLE_SPAWNER_SITE(next_source());
            sfx_play(SFX_TICK);
            (void)fx_spawn(SPR_FX_MUZZLE, 2,
                (i16)sx(c) << 3, (i16)sy(c) << 3, 12);
        }
        return;
    }
    {
        u8 turn = (u8)(puzzle_spawner_clock & CLOCK_TURN);
        u8 c = PUZZLE_SPAWNER_SITE(next_source());
        if (puzzle_spawner_send(sx(c), sy(c), 0))
            puzzle_spawner_clock = (u8)((turn ^ CLOCK_TURN) | period_steps());
        else
            puzzle_spawner_clock = (u8)(turn | (SPAWN_RETRY + SPAWN_TELL));
    }
}

void puzzle_spawner_kill_drop(u8 j, u8 eid) BANKED {
    fix8_t x = entities[j].x, y = entities[j].y;
    if (entities[j].x_frac == PUZZLE_SPAWN_TAG) {
        // One in four leaves a single coin; never a heart, item or tool.
        if ((rng_next_u8() & 3) == 0) pickup_spawn(PICKUP_COIN_1, x, y);
        return;
    }
    if (!antidote_try_drop(eid, x, y)) pickup_roll_drop(x, y);
}

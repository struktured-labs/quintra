#pragma bank 41

// Riftwild hidden mini dungeons (#1274, #1278). Three per region, none
// signposted; the Echo Chime makes each one's tell glint.
//  * The fairy ring: a Morningstar swing started by a hero standing inside
//    the ring opens a stair in its heart (no other weapon, no swing from
//    outside).
//  * Secret rocks A and B: one stone of a short field row breaks to a bomb
//    burst, a Rift Bomb or the Morningstar head and leaves a stair. One of
//    the two wears a hairline crack. Every other rock stays a rock.
// Each stair leads to three compact rooms: an entry, a trial (the ring's
// fight, rock A's cave fight, rock B's plate puzzle) and a reward room (an
// Iron Heart, coins and a full heal; rock B a Wild Chart or tool instead of
// the heart).
//
// State costs zero new save bytes (hbits below), cleared with the region
// (regional_riftwild.c). A room is world_screen 51 + dungeon * 3 + room;
// world_return_screen low 6 bits hold the parent field, as for dens and
// caves.
//
// This file also holds the Riftwild portal and room-generation dispatchers,
// moved here from bank 18 (riftwild_den.c) to make room for the hook.

#include <gb/gb.h>

#include "audio/sfx.h"
#include "core/rng.h"
#include "core/types.h"
#include "game/dungeon_director.h"
#include "game/dungeon_law.h"
#include "game/companion.h"
#include "game/entity.h"
#include "game/enemy_ai.h"
#include "game/enemy_new_ai.h"
#include "game/enemy_odd.h"
#include "game/exit_confirm.h"
#include "game/loop.h"
#include "game/pickup.h"
#include "game/player.h"
#include "game/powerup.h"
#include "game/procgen.h"
#include "game/riftwild_den.h"
#include "game/riftwild_hidden.h"
#include "game/riftwild_phase.h"
#include "game/riftwild_setpiece.h"
#include "game/room.h"
#include "game/run_state.h"
#include "game/secret_merchant.h"
#include "input/input.h"
#include "render/hud.h"
#include "render/riftwild_art.h"
#include "render/tiles.h"
#include "content.h"

// Per-dungeon state, three bits each: opened, claimed, given (the coins and
// heal laid out). Ring: stage_perks 10..12; rock A: 13..15; rock B:
// powerup_shrines 4..5, claimed as its reward appears (the vault rule), so
// claimed doubles as given.
#define HD_RING   0
#define HD_ROCK_A 1
#define HD_ROCK_B 2
#define HB_OPEN   1
#define HB_CLAIM  2
#define HB_GIVEN  4

// No WRAM of its own (the stack floor is tight): a Chime rung in the Pack
// is a riftwild_den_armed bit, and the trial gate is its door tile.
#define RING_CHIMED 0x08
#define gate_open() (room_tilemap[8][ROOM_W - 1] == BGT_DOOR)

static u8 hbits(u8 d) {
    u8 hi = (u8)(run_state.stage_perks >> 8);
    if (d == HD_RING) return (u8)((hi >> 2) & 7);
    if (d == HD_ROCK_A) return (u8)(hi >> 5);
    hi = (u8)((run_state.powerup_shrines >> 4) & 3);
    return (hi & HB_CLAIM) ? (u8)(hi | HB_GIVEN) : hi;
}

static void hset(u8 d, u8 m) {
    if (d == HD_RING) run_state.stage_perks |= (u16)((u16)m << 10);
    else if (d == HD_ROCK_A) run_state.stage_perks |= (u16)((u16)m << 13);
    else run_state.powerup_shrines |= (u8)((u8)(m & 3) << 4);
}

static u8 ring_open(void) {
    return hbits(HD_RING) & HB_OPEN;
}

static u8 in_hidden(void) {
    return (run_state.world_mode
        && run_state.world_screen >= RIFT_HIDDEN_SCREEN_BASE) ? 1 : 0;
}

// The current hidden dungeon (0..2) and room (0..2).
static u8 cur_dungeon(void) {
    u8 s = (u8)(run_state.world_screen - RIFT_HIDDEN_SCREEN_BASE), d = 0;
    while (s >= RIFT_RING_ROOMS && d < RIFT_HIDDEN_DUNGEONS - 1) {
        s -= RIFT_RING_ROOMS;
        d++;
    }
    return d;
}

static u8 cur_room(void) {
    return (u8)(run_state.world_screen - RIFT_HIDDEN_SCREEN_BASE
        - cur_dungeon() * RIFT_RING_ROOMS);
}

// Fixture fields keep their authored layouts (riftwild_setpiece.c
// fixture_field): 1 3 5 8 16 17 21 23 27 29 30 32 34.
static const u8 fixture_bits[5] = { 0x2A, 0x01, 0xA3, 0x68, 0x05 };

static u8 ordinary(u8 s) {
    u8 d;
    if (fixture_bits[s >> 3] & (u8)(1u << (s & 7))) return 0;
    for (d = 0; d < RIFT_DEN_COUNT; ++d)
        if (riftwild_den_field_of(d) == s) return 0;
    return secret_cave_field_index(s) == 0xFF ? 1 : 0;
}

static u8 seed_hash(void) {
    u8 h = (u8)run_state.run_seed;
    h ^= (u8)((u8)(run_state.run_seed >> 8) * 3u);
    h ^= (u8)((u8)(run_state.run_seed >> 16) * 5u);
    h ^= (u8)((u8)(run_state.run_seed >> 24) * 7u);
    h ^= (u8)(run_state.riftwild_region * 0x71u);
    return h;
}

// The first ordinary field from a seeded start, skipping a and b.
static u8 scan(u8 h, u8 a, u8 b) {
    u8 s = rng_mod8(h, 36), k;
    for (k = 0; k < 36; ++k) {
        if (s != a && s != b && ordinary(s)) return s;
        if (++s >= 36) s = 0;
    }
    return 0xFF;
}

u8 riftwild_ring_field(void) BANKED {
    if (!run_state.world_mode) return 0xFF;
    return scan((u8)(seed_hash() + 0xA7u), 0xFF, 0xFF);
}

// Rock A, then rock B: ordinary fields other than the ring's and each other.
u8 riftwild_rock_field(u8 k) BANKED {
    u8 ring, a;
    if (!run_state.world_mode) return 0xFF;
    ring = riftwild_ring_field();
    a = scan((u8)(seed_hash() + 0x3Du), ring, 0xFF);
    return k ? scan((u8)(seed_hash() + 0xD3u), ring, a) : a;
}

static u8 field_now(void) {
    return (run_state.world_mode && run_state.world_screen < RIFT_DEN_SCREEN_BASE)
        ? 1 : 0;
}

// Which rock this field holds (0 = A, 1 = B), or 0xFF.
static u8 rock_k(void) {
    if (!field_now()) return 0xFF;
    if (riftwild_rock_field(0) == run_state.world_screen) return 0;
    if (riftwild_rock_field(1) == run_state.world_screen) return 1;
    return 0xFF;
}

// The packed rock (riftwild_hidden.h). The seed picks the secret's place in
// the row and which of the two rocks wears the hairline crack.
u8 riftwild_rock_here(void) BANKED {
    u8 k = rock_k(), h, r;
    if (k == 0xFF) return 0xFF;
    h = (u8)(seed_hash() ^ (k ? 0x5Au : 0xC3u)
        ^ (u8)(run_state.world_screen * 7u));
    r = (u8)((h & 3) | (h & 4) | (k ? RIFT_ROCK_IS_B : 0));
    if ((u8)((seed_hash() >> 7) & 1) == k && !(hbits((u8)(k + 1)) & HB_OPEN))
        r |= RIFT_ROCK_CRACK;
    return r;
}

// The ring in the current field: its anchor when this is the ring field and
// the set-piece pass placed it, else 0xFF.
static u8 ring_here(void) {
    if (!field_now() || riftwild_setpiece_id != RIFT_RING_PIECE
        || riftwild_ring_field() != run_state.world_screen) return 0xFF;
    return riftwild_setpiece_x;
}

#define RING_FORCE_X 12   // == RING_FORCE_Y
#define RING_FORCE_Y 12
#define HEART_X ((u8)(riftwild_setpiece_x + 3))
#define HEART_Y ((u8)(riftwild_setpiece_y + 3))

static void world_set(u8 x, u8 y, u8 tile) {
    if (y < ROOM_H) {
        if (x < ROOM_W) room_tilemap[y][x] = tile;
        else room_world_extension[y][x - ROOM_W] = tile;
    } else room_world_bottom[y - ROOM_H][x] = tile;
}

static u8 world_get(u8 x, u8 y) {
    if (y < ROOM_H) {
        if (x < ROOM_W) return room_tilemap[y][x];
        return room_world_extension[y][x - ROOM_W];
    }
    return room_world_bottom[y - ROOM_H][x];
}

static void live_set(u8 x, u8 y, u8 tile, u8 attr) {
    world_set(x, y, tile);
    wait_vbl_done();
    VBK_REG = 0;
    set_bkg_tiles(ROOM_BG_MAP_X(x), ROOM_BG_MAP_Y(y), 1, 1, &tile);
    VBK_REG = 1;
    set_bkg_tiles(ROOM_BG_MAP_X(x), ROOM_BG_MAP_Y(y), 1, 1, &attr);
    VBK_REG = 0;
}

// The fairy ring (riftwild_setpiece.c piece 9), 'k' stumps and 'f' flowers.
static const char ring_rows[RIFT_RING_SIZE][RIFT_RING_SIZE + 1] = {
    "..kkk..", ".k...k.", "k.fff.k", "..f.f..", "..fff..", ".k...k.",
    "..kkk..",
};

static u8 field_floor(void) {
    u8 zone = (u8)(run_state.world_screen / 6);
    if (zone == 0) return BGT_WILD_SNOW;
    if (zone == 4) return BGT_WILD_MUD;
    if (zone == 5) return BGT_WILD_SAND;
    return BGT_GRASS;
}

// A ring field too tight for the set-piece lattice: carve a meadow south-
// east of the trail cross, clear of the edge mouths and of every field-
// secret anchor (x 2..8 or 21..27), and plant the ring there.
static void force_ring(void) {
    u8 x, y, t, floor = field_floor();
    for (y = 0; y < RIFT_RING_SIZE + 2; ++y)
        for (x = 0; x < RIFT_RING_SIZE + 2; ++x) {
            t = floor;
            if (x && y && x <= RIFT_RING_SIZE && y <= RIFT_RING_SIZE) {
                char c = ring_rows[y - 1][x - 1];
                if (c == 'k') t = BGT_WILD_STUMP;
                else if (c == 'f') t = BGT_WILD_FLOWER;
            }
            world_set((u8)(RING_FORCE_X - 1 + x), (u8)(RING_FORCE_Y - 1 + y), t);
        }
    riftwild_setpiece_id = RIFT_RING_PIECE;
    riftwild_setpiece_x = riftwild_setpiece_y = RING_FORCE_X;
}

// The rock row in its cleared patch (the set-piece pass reserved it): four
// stones of one kind, the secret among them; a broken secret is its stair.
// Authored route tiles (trail, stairs) are never overwritten.
static void stamp_rocks(u8 r) {
    u8 x, y, t, floor = field_floor();
    for (y = RIFT_ROCK_BOX_LO; y <= RIFT_ROCK_BOX_HI; ++y)
        for (x = RIFT_ROCK_BOX_X0; x <= RIFT_ROCK_BOX_X1; ++x) {
            t = (u8)(world_get(x, y) & 0x7F);
            if (t == BGT_PATH || t == BGT_PORTAL) continue;
            world_set(x, y, (y == RIFT_ROCK_Y(r) && x >= RIFT_ROCK_ROW_X
                && x < RIFT_ROCK_ROW_X + RIFT_ROCK_ROW_LEN)
                ? BGT_WILD_STONE : floor);
        }
    if (hbits((r & RIFT_ROCK_IS_B) ? HD_ROCK_B : HD_ROCK_A) & HB_OPEN)
        world_set(RIFT_ROCK_X(r), RIFT_ROCK_Y(r), BGT_PORTAL);
}

// The hairline crack: one tile of Riftwild art stamped over the stone, after
// the set-piece pass (which keeps the patch free and so has a stamp slot to
// spare: one large piece per field uses at most three).
static void stamp_crack(u8 r) {
    u8 x = RIFT_ROCK_X(r), y = RIFT_ROCK_Y(r);
    if (rw_stamp_n >= RW_STAMP_MAX) return;
    rw_stamp_x[rw_stamp_n] = x;
    rw_stamp_y[rw_stamp_n] = y;
    rw_stamp_w[rw_stamp_n] = rw_stamp_h[rw_stamp_n] = 1;
    rw_stamp_art[rw_stamp_n] = RWA_ROCK_CRACK;
    rw_stamp_attr[rw_stamp_n] = BGPAL_WALL | 0x08;   // VRAM bank 1 art
    rw_stamp_n++;
    if (rw_box_x0 == 0xFF) {
        rw_box_x0 = x; rw_box_y0 = y;
        rw_box_x1 = (u8)(x + 1); rw_box_y1 = (u8)(y + 1);
        return;
    }
    if (x < rw_box_x0) rw_box_x0 = x;
    if (y < rw_box_y0) rw_box_y0 = y;
    if (x + 1 > rw_box_x1) rw_box_x1 = (u8)(x + 1);
    if (y + 1 > rw_box_y1) rw_box_y1 = (u8)(y + 1);
}

void riftwild_ring_stamp_field(void) BANKED {
    u8 r;
    riftwild_den_armed &= (u8)~RING_CHIMED;
    if (!field_now()) return;
    r = riftwild_rock_here();
    if (r != 0xFF) {
        stamp_rocks(r);
        if (r & RIFT_ROCK_CRACK) stamp_crack(r);
        riftwild_den_armed |= RIFT_HIDDEN_ARMED;
        return;
    }
    if (riftwild_ring_field() != run_state.world_screen) return;
    if (riftwild_setpiece_id != RIFT_RING_PIECE) force_ring();
    if (ring_open()) world_set(HEART_X, HEART_Y, BGT_PORTAL);
    riftwild_den_armed |= RIFT_HIDDEN_ARMED;
}

static void glint(u8 x, u8 y) {
    fx_spawn(SPR_FX_IMPACT, 6, (i16)((u16)x << 3), (i16)((u16)y << 3), 24);
}

static void reveal(u8 x, u8 y) {
    live_set(x, y, BGT_PORTAL, BGPAL_FLOOR);
    glint(x, y);
    room_shake(1, 10);
    sfx_play(SFX_PUZZLE);
}

void riftwild_ring_swing(void) BANKED {
    u8 fx, fy;
    if (ring_here() == 0xFF || ring_open()) return;
    // Inside the ring: the feet stand on the meadow within the stumps.
    fx = (u8)((player.x + 8) >> 3);
    fy = (u8)((player.y + 12) >> 3);
    if (fx <= riftwild_setpiece_x || fx >= riftwild_setpiece_x + 6
        || fy <= riftwild_setpiece_y || fy >= riftwild_setpiece_y + 6)
        return;
    hset(HD_RING, HB_OPEN);
    // Opened underfoot, the stair would swallow the hero before it is seen:
    // step back onto the meadow flower south of the heart first.
    if (fx == HEART_X && fy == HEART_Y) player.y += 8;
    reveal(HEART_X, HEART_Y);
}

u8 riftwild_rock_strike(u8 tx, u8 ty, u8 reach) BANKED {
    u8 r, d, x, y, i;
    // Off the row (the Morningstar head calls this every frame it touches
    // any stone): skip the field lookup, a dozen banked calls.
    if ((u8)(tx + reach) < RIFT_ROCK_ROW_X
        || tx > (u8)(RIFT_ROCK_ROW_X + RIFT_ROCK_ROW_LEN - 1 + reach)
        || (u8)(ty + reach) < 14 || ty > (u8)(15 + reach)) return 0;
    r = riftwild_rock_here();
    if (r == 0xFF) return 0;
    d = (r & RIFT_ROCK_IS_B) ? HD_ROCK_B : HD_ROCK_A;
    x = RIFT_ROCK_X(r);
    y = RIFT_ROCK_Y(r);
    if ((hbits(d) & HB_OPEN) || (u8)(tx + reach) < x || tx > (u8)(x + reach)
        || (u8)(ty + reach) < y || ty > (u8)(y + reach)) return 0;
    hset(d, HB_OPEN);
    // The crack art is a set-piece stamp over the stone: retire it, or it
    // would keep drawing over the stair on every scroll.
    for (i = 0; i < rw_stamp_n; ++i)
        if (rw_stamp_x[i] == x && rw_stamp_y[i] == y) rw_stamp_w[i] = 0;
    reveal(x, y);
    return 1;
}

void riftwild_ring_chime(void) BANKED {
    u8 r = riftwild_rock_here();
    if ((r != 0xFF && !(hbits((r & RIFT_ROCK_IS_B) ? HD_ROCK_B : HD_ROCK_A)
            & HB_OPEN))
        || (ring_here() != 0xFF && !ring_open()))
        riftwild_den_armed |= RING_CHIMED;
}

static u8 ring_portal(u8 tx, u8 ty) {
    u8 r, d = 0xFF;
    if (in_hidden()) {
        // Every stair down here climbs back to the parent field.
        run_state.world_screen = (u8)(run_state.world_return_screen & 0x3Fu);
        return 1;
    }
    r = riftwild_rock_here();
    if (r != 0xFF) {
        if (tx == RIFT_ROCK_X(r) && ty == RIFT_ROCK_Y(r))
            d = (r & RIFT_ROCK_IS_B) ? HD_ROCK_B : HD_ROCK_A;
    } else if (ring_here() != 0xFF && tx == HEART_X && ty == HEART_Y)
        d = HD_RING;
    if (d == 0xFF || !(hbits(d) & HB_OPEN)) return 0;
    run_state.world_return_screen = (u8)(run_state.world_screen
        | (run_state.world_return_screen & RIFTWELL_USED_FLAG));
    run_state.world_screen = (u8)(RIFT_HIDDEN_SCREEN_BASE + d * RIFT_RING_ROOMS);
    return 1;
}

// ---------------------------------------------------------------- rooms

static u8 enemy_count(void) {
    u8 i, n = 0;
    for (i = 0; i < MAX_ENTITIES; ++i)
        if ((entities[i].flags & EF_ACTIVE) && entities[i].type == ENT_ENEMY)
            n++;
    return n;
}

static u8 heart_waiting(void) {
    u8 i;
    for (i = 0; i < MAX_ENTITIES; ++i)
        if ((entities[i].flags & EF_ACTIVE) && entities[i].type == ENT_PICKUP
            && entities[i].ai_data[0] == PICKUP_ITEM
            && entities[i].ai_data[1] == ITEM_INDEX_IRON_HEART) return 1;
    return 0;
}

static void mark(u8 idx) {
    if (idx != 0xFF) pickup_mark_persistent(idx);
}

static void heal_full(void) {
    player.hp = player.hp_max;
    player.mp = player.mp_max;
    hud_redraw_all();
    sfx_play(SFX_CLEAR);
}

// Wild Chart: the next dungeon's complete layout, OR-ed into any chart the
// village already queued (the dens' and field secrets' rule). 0 when the
// whole layout is already known.
static u8 wild_chart(void) {
    if ((run_state.next_dungeon_reveal & run_state.next_dungeon_reveal_hi
            & run_state.next_dungeon_reveal_xhi) == 0xFF) return 0;
    run_state.next_dungeon_reveal = 0xFF;
    run_state.next_dungeon_reveal_hi = 0xFF;
    run_state.next_dungeon_reveal_xhi = 0xFF;
    run_state.next_dungeon_reveal_xxhi = 0x3F;
    hud_show_word(NW_CHART);
    return 1;
}

// The reward rooms. Every pickup is persistent, so it waits for the hero
// (#1264).
// Ring and rock A: an Iron Heart (+2 max HP), coins and a full heal. The
// coins and heal come once (the GIVEN bit, set as they appear), so
// re-entering never refills them. The Iron Heart is laid out again on
// every entry until it is picked up, so leaving never loses it; the pickup
// itself sets the claim (riftwild_hidden_tick). A hero already at HP_CAP
// could never take it (the pickup refuses a capped stat), so that hero's
// dungeon is claimed without one.
// Rock B (no heart container, #1276's budget): a Wild Chart (or a dungeon
// tool when the next layout is already known), more coins and a full heal,
// claimed as they appear (the vault rule).
static void grant_reward(u8 d) {
    if (d == HD_ROCK_B) {
        if (hbits(d) & HB_CLAIM) return;
        hset(d, HB_CLAIM);
        if (!wild_chart())
            mark(pickup_spawn_item((u8)(22 + run_state.riftwild_region % 5),
                FIX8(76), FIX8(52)));
        mark(pickup_spawn(PICKUP_COIN_5, FIX8(48), FIX8(64)));
        mark(pickup_spawn(PICKUP_COIN_5, FIX8(76), FIX8(72)));
        mark(pickup_spawn(PICKUP_COIN_5, FIX8(104), FIX8(64)));
        heal_full();
        return;
    }
    if (!(hbits(d) & HB_GIVEN)) {
        hset(d, HB_GIVEN);
        mark(pickup_spawn(PICKUP_COIN_5, FIX8(56), FIX8(64)));
        mark(pickup_spawn(PICKUP_COIN_5, FIX8(96), FIX8(64)));
        heal_full();
    }
    if (hbits(d) & HB_CLAIM) return;
    if (player.hp_max >= HP_CAP) {
        hset(d, HB_CLAIM);
        return;
    }
    mark(pickup_spawn_item(ITEM_INDEX_IRON_HEART, FIX8(76), FIX8(52)));
}

// Decor, per dungeon, kept off the centre (procgen's safe arrival point)
// and the door lanes (rows 8..9, columns 9..10).
// Ring: a ring of eight crystal lamps round the room's heart.
static const u8 lamp_x[8] = { 7, 12, 5, 14, 5, 14, 7, 12 };
static const u8 lamp_y[8] = { 4, 4, 6, 6, 11, 11, 13, 13 };
// Rock A: a cave of fallen boulders, two clusters a side.
static const u8 boulder_x[8] = { 3, 4, 15, 16, 3, 4, 15, 16 };
static const u8 boulder_y[8] = { 4, 4, 4, 4, 12, 12, 12, 12 };
// Rock B: a crystal pair at each corner of the hall.
static const u8 shard_x[8] = { 2, 3, 16, 17, 2, 3, 16, 17 };
static const u8 shard_y[8] = { 2, 2, 2, 2, 14, 14, 14, 14 };

// Rock B's trial: three pressure plates, each under a row of one, two or
// three stones (stones, not crystals: a shot must not erase the clue); step
// them in that order (the SEQ secret's rule). A wrong plate lifts every
// pressed one.
static const u8 plate_x[3] = { 5, 10, 15 };
static const u8 plate_y[3] = { 6, 12, 6 };
static const u8 plate_perm[6][3] = {
    { 1, 2, 3 }, { 1, 3, 2 }, { 2, 1, 3 },
    { 2, 3, 1 }, { 3, 1, 2 }, { 3, 2, 1 },
};
static const u8 *plate_counts(void) {
    return plate_perm[rng_mod8((u8)(seed_hash() ^ 0x29u), 6)];
}
// The plate that last refused the hero, so standing on it refuses once.
static u8 plate_refused = 0xFF;

static void paint_room(u8 d, u8 room) {
    u8 x, y, t;
    u8 last = (u8)(room + 1 == RIFT_RING_ROOMS);
    const u8 *dx = d == HD_RING ? lamp_x : d == HD_ROCK_A ? boulder_x : shard_x;
    const u8 *dy = d == HD_RING ? lamp_y : d == HD_ROCK_A ? boulder_y : shard_y;
    for (y = 0; y < ROOM_H; ++y)
        for (x = 0; x < ROOM_W; ++x) {
            t = BGT_FLOOR;
            if (y == 0 || y == ROOM_H - 1 || x == 0 || x == ROOM_W - 1)
                t = BGT_WALL;
            else if (d == HD_RING) {
                if (((u8)(x * 3 + y * 5 + room) & 7) == 0) t = BGT_FLOOR3;
            } else if (d == HD_ROCK_A) {
                if (((u8)(x * 5 + y * 3 + room) % 7) == 0) t = BGT_FLOOR2;
            } else if (((x ^ y) & 3) == 0 && ((x + y) & 4)) t = BGT_FLOOR3;
            room_tilemap[y][x] = t;
        }
    for (x = 0; x < 8; ++x)
        room_tilemap[dy[x]][dx[x]] = d == HD_ROCK_A ? BGT_WILD_STONE : BGT_CRYSTAL;
    if (d == HD_ROCK_B && room == 1) {
        const u8 *n = plate_counts();
        u8 claimed = hbits(d) & HB_CLAIM;
        for (x = 0; x < 3; ++x) {
            room_tilemap[plate_y[x]][plate_x[x]] =
                claimed ? BGT_SWITCH_PRESSED : BGT_SWITCH;
            for (y = 0; y < n[x]; ++y)
                room_tilemap[(u8)(plate_y[x] - 2)][(u8)(plate_x[x] - 1 + y)] =
                    BGT_WILD_STONE;
        }
    }
    if (room) room_tilemap[8][0] = room_tilemap[9][0] = BGT_DOOR;
    if (!last) room_tilemap[8][ROOM_W - 1] = room_tilemap[9][ROOM_W - 1] =
        (room == 0 || (hbits(d) & HB_CLAIM)) ? BGT_DOOR : BGT_PILLAR;
    // The stair back up: the entry's north-west corner, the reward room's
    // south-east, as in the dens.
    if (room == 0) room_tilemap[3][3] = BGT_PORTAL;
    if (last) room_tilemap[13][16] = BGT_PORTAL;
}

void riftwild_hidden_build_room(void) BANKED {
    u8 d, room;
    if (run_state.world_screen >= RIFT_HIDDEN_SCREEN_END) {
        // Corrupt suspend: back to the parent field.
        run_state.world_screen = (u8)(run_state.world_return_screen & 0x3Fu);
    }
    d = cur_dungeon();
    room = cur_room();
    procgen_current_room_is_boss = 0;
    procgen_current_room_is_large = 0;
    dungeon_director_reset();
    room_district_label_ticks = 0;
    rng_seed(procgen_room_seed(run_state.run_seed, run_state.biome_id,
        (u8)(0xD0u ^ run_state.world_screen
            ^ (u8)(run_state.riftwild_region * 0x35u))));
    paint_room(d, room);
    entity_init_room();
    companion_spawn_current();
    room_spawn_progression_fixture();
    if (room == 1 && d != HD_ROCK_B && !(hbits(d) & HB_CLAIM)) {
        // The ring's trial and rock A's cave fight, from different spots;
        // the cave brings one more foe.
        static const u8 sx[10] = { 14, 15, 11, 15, 8,   6, 13, 6, 13, 10 };
        static const u8 sy[10] = { 3, 12, 8, 8, 12,     6, 6, 11, 11, 3 };
        u8 i, o = d == HD_ROCK_A ? 5 : 0;
        u8 n = (u8)(3 + (d == HD_ROCK_A ? 1 : 0)
            + (run_state.riftwild_region ? 1 : 0)
            + (run_state.riftwild_region > 1 && d == HD_RING ? 1 : 0));
        for (i = 0; i < n; ++i) {
            u8 idx = enemy_spawn(dungeon_director_pick_stage_enemy(
                run_state.bosses_beaten), sx[o + i], sy[o + i]);
            riftwild_harden_enemy(idx, i);
        }
    } else if (room == 2) grant_reward(d);
    riftwild_den_armed = (u8)((riftwild_den_armed & 0x02) | RIFT_HIDDEN_ARMED);
    player.iframes = 60;
}

static void open_gate(void) {
    live_set(ROOM_W - 1, 8, BGT_DOOR, BGPAL_DOOR);
    live_set(ROOM_W - 1, 9, BGT_DOOR, BGPAL_DOOR);
    sfx_play(SFX_CLEAR);
}

// Rock B's plate puzzle, every pass (a plate crossed at a run is only a few
// frames underfoot). Progress lives in the plate tiles themselves.
static void plates(void) {
    const u8 *n;
    u8 i, k, pressed = 0, fx, fy;
    if (gate_open()) return;
    fx = (u8)((player.x + 8) >> 3);
    fy = (u8)((player.y + 12) >> 3);
    for (i = 0; i < 3; ++i)
        if (fx == plate_x[i] && fy == plate_y[i]) break;
    if (i == 3) { plate_refused = 0xFF; return; }
    if (room_tilemap[fy][fx] != BGT_SWITCH || plate_refused == i) return;
    for (k = 0; k < 3; ++k)
        if (room_tilemap[plate_y[k]][plate_x[k]] == BGT_SWITCH_PRESSED)
            pressed++;
    n = plate_counts();
    if (n[i] == (u8)(pressed + 1)) {
        // #2092: the pads' rising step (C5, E5), then the gate's sting.
        plate_refused = 0xFF;    // a pressed plate ends the last refusal
        live_set(fx, fy, BGT_SWITCH_PRESSED, BGPAL_DOOR);
        if (pressed + 1 == 3) open_gate();
        else sfx_play_step(pressed ? 2 : 0);
        return;
    }
    // A wrong plate refuses even as the first one (it used to be silent),
    // and lifts every pressed plate.
    plate_refused = i;
    for (k = 0; k < 3; ++k)
        if (room_tilemap[plate_y[k]][plate_x[k]] == BGT_SWITCH_PRESSED)
            live_set(plate_x[k], plate_y[k], BGT_SWITCH, BGPAL_DOOR);
    sfx_play(SFX_REFUSE);
}

void riftwild_hidden_tick(void) BANKED {
    u8 d, room, r;
    if (!run_state.world_mode) {
        riftwild_den_armed &= (u8)~RIFT_HIDDEN_ARMED;
        return;
    }
    if (!in_hidden()) {
        if (riftwild_den_armed & RING_CHIMED) {
            riftwild_den_armed &= (u8)~RING_CHIMED;
            r = riftwild_rock_here();
            if (r != 0xFF) glint(RIFT_ROCK_X(r), RIFT_ROCK_Y(r));
            else if (ring_here() != 0xFF) glint(HEART_X, HEART_Y);
            else return;
            hud_show_word(NW_SCOUT);
        }
        return;
    }
    d = cur_dungeon();
    room = cur_room();
    if (d == HD_ROCK_B) {
        if (room == 1) plates();
        return;   // claimed as its reward appears
    }
    // Per loop pass, as the den tick counts (a VBlank count could sit on
    // one phase of a steady 2-frame pass and never reach 0).
    if (((u8)loop_frame_counter & 7) || (hbits(d) & HB_CLAIM)) return;
    if (room == 2) {
        if (!heart_waiting()) hset(d, HB_CLAIM);
        return;
    }
    if (room == 1 && !gate_open() && !enemy_count()) open_gate();
}

// ------------------------------------------------- moved from riftwild_den.c

// Every Riftwild portal tile: the fairy-ring stairs, then den and cave
// stairs, then the authored arch, vault, and cave staircase fixtures.
u8 riftwild_take_portal(u8 tx, u8 ty) BANKED {
    const zelda_screen_t *cell;
    if (ring_portal(tx, ty)) return 0;
    if (secret_cave_portal(tx, ty)) return 0;
    if (riftwild_den_portal(tx, ty)) return 0;
    cell = &zelda_overworlds[0].screen_grid[run_state.world_screen];
    if (cell->kind == ZELDA_CELL_DUNGEON_ENTRANCE) {
        // #282: a stage gate holds on its two-A prompt (1 = stay put).
        if (exit_confirm_portal()) return 1;
        run_state_enter_from_world();
    } else if (cell->kind == ZELDA_CELL_VAULT) {
        run_state.world_screen =
            (u8)(run_state.world_return_screen & 0x3Fu);
    } else if (cell->stairs != ID_NONE_U8) {
        run_state.world_return_screen = (u8)(run_state.world_screen
            | (run_state.world_return_screen & RIFTWELL_USED_FLAG));
        run_state.world_screen = cell->stairs;
    }
    return 0;
}

// Room-generation entry point: the fairy-ring rooms, caves and dens build
// their own compact rooms; every other room (dungeon, town, Riftwild field)
// runs the shared procgen body.
void procgen_generate_current_room(void) BANKED {
    law_switch_x = 0xFF;   // #1092: dungeon_law_apply_room sets it again
    room_visit_open();     // #1819
    if (in_hidden()) riftwild_hidden_build_room();
    else if (run_state.world_mode
        && run_state.world_screen >= SECRET_CAVE_SCREEN_BASE)
        secret_cave_build_room();
    else if (RUN_IN_RIFT_DEN()) riftwild_den_build_room();
    else procgen_generate_room_body();
    // After the room body (or a den/cave) so bank 4 does not pay for the
    // banked call. The function no-ops unless this is the shrine cell.
    powerup_place_room_shrine();
    new_monsters_post_spawn();
    odd_monsters_post_spawn();
    // Despawn after the body so tile/loot RNG stays identical; then count
    // the visit so a bounce-back stays empty. A New Monsters foyer warp
    // sets room_respawn_bypass so this room can refill without being
    // treated as a new visit.
    // #1087: an uncleared room seen recently comes back without the bodies
    // already felled there.
    room_respawn_kills = 0;
    if (!room_respawn_bypass) {
        u8 cooled = run_state_room_on_cooldown();
        if (cooled) run_state_despawn_cooled_enemies(cooled);
        // A CONTINUE is the same visit: counting it refilled a cleared room
        // after four of them (#1819).
        if (!RUN_VISIT_RESUMING()) run_state_note_room_visit();
    }
    room_visit_close();
    // #1087: tag the bodies this room generated; only their deaths count.
    run_state_mark_room_bodies();
}

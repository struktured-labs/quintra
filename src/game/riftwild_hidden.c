#pragma bank 41

// Riftwild hidden mini dungeons (#1274). One fairy ring per region is a
// secret: nothing marks it but the formation itself, and the Echo Chime
// makes its heart glint. A Morningstar swing started by a hero standing
// inside the ring opens a stair in the heart (no other weapon, and no swing
// from outside). The stair leads to three compact rooms: an entry, a trial
// fight, and a reward room (Iron Heart, coins, full heal).
//
// State costs zero new save bytes: stage_perks bits 10 (opened) and 11
// (reward claimed), cleared with the region (regional_riftwild.c). The
// room is world_screen 51 + room; world_return_screen low 6 bits hold the
// parent field, as for dens and caves.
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
#include "render/tiles.h"
#include "content.h"

#define RING_OPEN_HI  ((u8)(RIFT_HIDDEN_RING_OPEN_BIT >> 8))
#define RING_CLAIM_HI ((u8)(RIFT_HIDDEN_RING_CLAIM_BIT >> 8))
#define RING_GIVEN_HI ((u8)(RIFT_HIDDEN_RING_GIVEN_BIT >> 8))

// No WRAM of its own (the stack floor is tight): a Chime rung in the Pack
// is a riftwild_den_armed bit, and the trial gate is its door tile.
#define RING_CHIMED 0x08
#define gate_open() (room_tilemap[8][ROOM_W - 1] == BGT_DOOR)

static u8 hi_bits(void) {
    return (u8)(run_state.stage_perks >> 8);
}

static u8 ring_open(void) {
    return (hi_bits() & RING_OPEN_HI) ? 1 : 0;
}

static u8 ring_claimed(void) {
    return (hi_bits() & RING_CLAIM_HI) ? 1 : 0;
}

static u8 in_hidden(void) {
    return (run_state.world_mode
        && run_state.world_screen >= RIFT_HIDDEN_SCREEN_BASE) ? 1 : 0;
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

u8 riftwild_ring_field(void) BANKED {
    u8 h, s, k;
    if (!run_state.world_mode) return 0xFF;
    h = (u8)run_state.run_seed;
    h ^= (u8)((u8)(run_state.run_seed >> 8) * 3u);
    h ^= (u8)((u8)(run_state.run_seed >> 16) * 5u);
    h ^= (u8)((u8)(run_state.run_seed >> 24) * 7u);
    h ^= (u8)(run_state.riftwild_region * 0x71u);
    h += 0xA7u;
    s = rng_mod8(h, 36);
    for (k = 0; k < 36; ++k) {
        if (ordinary(s)) return s;
        if (++s >= 36) s = 0;
    }
    return 0xFF;
}

// The ring in the current field: its anchor when this is the ring field and
// the set-piece pass placed it, else 0xFF.
static u8 ring_here(void) {
    if (!run_state.world_mode || in_hidden()
        || run_state.world_screen >= RIFT_DEN_SCREEN_BASE
        || riftwild_setpiece_id != RIFT_RING_PIECE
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

void riftwild_ring_stamp_field(void) BANKED {
    riftwild_den_armed &= (u8)~RING_CHIMED;
    if (!run_state.world_mode || run_state.world_screen >= RIFT_DEN_SCREEN_BASE
        || riftwild_ring_field() != run_state.world_screen) return;
    if (riftwild_setpiece_id != RIFT_RING_PIECE) force_ring();
    if (ring_open()) world_set(HEART_X, HEART_Y, BGT_PORTAL);
    riftwild_den_armed |= RIFT_HIDDEN_ARMED;
}

static void glint(void) {
    fx_spawn(SPR_FX_IMPACT, 6, (i16)((u16)HEART_X << 3),
        (i16)((u16)HEART_Y << 3), 24);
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
    run_state.stage_perks |= RIFT_HIDDEN_RING_OPEN_BIT;
    // Opened underfoot, the stair would swallow the hero before it is seen:
    // step back onto the meadow flower south of the heart first.
    if (fx == HEART_X && fy == HEART_Y) player.y += 8;
    live_set(HEART_X, HEART_Y, BGT_PORTAL, BGPAL_FLOOR);
    glint();
    room_shake(1, 10);
    sfx_play(SFX_PUZZLE);
}

void riftwild_ring_chime(void) BANKED {
    if (ring_here() != 0xFF && !ring_open()) riftwild_den_armed |= RING_CHIMED;
}

static u8 ring_portal(u8 tx, u8 ty) {
    if (in_hidden()) {
        // Every stair down here climbs back to the parent field.
        run_state.world_screen = (u8)(run_state.world_return_screen & 0x3Fu);
        return 1;
    }
    if (ring_here() == 0xFF || !ring_open()
        || tx != HEART_X || ty != HEART_Y) return 0;
    run_state.world_return_screen = (u8)(run_state.world_screen
        | (run_state.world_return_screen & RIFTWELL_USED_FLAG));
    run_state.world_screen = RIFT_HIDDEN_SCREEN_BASE;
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

// The reward room. The coins and the full heal come once (the GIVEN bit,
// set as they appear, the den rule), so re-entering never refills them.
// The Iron Heart is laid out again on every entry until it is picked up, so
// leaving never loses it; the pickup itself sets the claim
// (riftwild_hidden_tick). A hero already at HP_CAP could never take it (the
// pickup refuses a capped stat), so the ring is claimed without one.
// Every pickup is persistent, so it waits for the hero (#1264).
static void grant_reward(void) {
    if (!(hi_bits() & RING_GIVEN_HI)) {
        run_state.stage_perks |= RIFT_HIDDEN_RING_GIVEN_BIT;
        mark(pickup_spawn(PICKUP_COIN_5, FIX8(56), FIX8(64)));
        mark(pickup_spawn(PICKUP_COIN_5, FIX8(96), FIX8(64)));
        player.hp = player.hp_max;
        player.mp = player.mp_max;
        hud_redraw_all();
        sfx_play(SFX_CLEAR);
    }
    if (ring_claimed()) return;
    if (player.hp_max >= HP_CAP) {
        run_state.stage_perks |= RIFT_HIDDEN_RING_CLAIM_BIT;
        return;
    }
    mark(pickup_spawn_item(ITEM_INDEX_IRON_HEART, FIX8(76), FIX8(52)));
}

// A ring of eight crystal lamps round the room's heart, open at the centre
// (procgen's safe arrival point) and on every side.
static const u8 lamp_x[8] = { 7, 12, 5, 14, 5, 14, 7, 12 };
static const u8 lamp_y[8] = { 4, 4, 6, 6, 11, 11, 13, 13 };

static void paint_room(u8 room) {
    u8 x, y;
    u8 last = (u8)(room + 1 == RIFT_RING_ROOMS);
    for (y = 0; y < ROOM_H; ++y)
        for (x = 0; x < ROOM_W; ++x)
            room_tilemap[y][x] = (y == 0 || y == ROOM_H - 1
                || x == 0 || x == ROOM_W - 1) ? BGT_WALL
                : ((u8)(x * 3 + y * 5 + room) & 7) == 0 ? BGT_FLOOR3
                : BGT_FLOOR;
    for (x = 0; x < 8; ++x) room_tilemap[lamp_y[x]][lamp_x[x]] = BGT_CRYSTAL;
    if (room) room_tilemap[8][0] = room_tilemap[9][0] = BGT_DOOR;
    if (!last) room_tilemap[8][ROOM_W - 1] = room_tilemap[9][ROOM_W - 1] =
        (room == 0 || ring_claimed()) ? BGT_DOOR : BGT_PILLAR;
    // The stair back up: the entry's north-west corner, the reward room's
    // south-east, as in the dens.
    if (room == 0) room_tilemap[3][3] = BGT_PORTAL;
    if (last) room_tilemap[13][16] = BGT_PORTAL;
}

void riftwild_hidden_build_room(void) BANKED {
    u8 room = (u8)(run_state.world_screen - RIFT_HIDDEN_SCREEN_BASE);
    if (room >= RIFT_RING_ROOMS) {
        // Corrupt suspend: back to the parent field.
        run_state.world_screen = (u8)(run_state.world_return_screen & 0x3Fu);
        room = 0;
    }
    procgen_current_room_is_boss = 0;
    procgen_current_room_is_large = 0;
    dungeon_director_reset();
    room_district_label_ticks = 0;
    rng_seed(procgen_room_seed(run_state.run_seed, run_state.biome_id,
        (u8)(0xD0u ^ run_state.world_screen
            ^ (u8)(run_state.riftwild_region * 0x35u))));
    paint_room(room);
    entity_init_room();
    companion_spawn_current();
    room_spawn_progression_fixture();
    if (room == 1 && !ring_claimed()) {
        static const u8 sx[5] = { 14, 15, 11, 15, 8 };
        static const u8 sy[5] = { 3, 12, 8, 8, 12 };
        u8 i, n = (u8)(3 + (run_state.riftwild_region ? 1 : 0)
            + (run_state.riftwild_region > 1 ? 1 : 0));
        for (i = 0; i < n; ++i) {
            u8 idx = enemy_spawn(dungeon_director_pick_stage_enemy(
                run_state.bosses_beaten), sx[i], sy[i]);
            riftwild_harden_enemy(idx, i);
        }
    } else if (room == 2) grant_reward();
    riftwild_den_armed = (u8)((riftwild_den_armed & 0x02) | RIFT_HIDDEN_ARMED);
    player.iframes = 60;
}

void riftwild_hidden_tick(void) BANKED {
    if (!run_state.world_mode) {
        riftwild_den_armed &= (u8)~RIFT_HIDDEN_ARMED;
        return;
    }
    if (!in_hidden()) {
        if (riftwild_den_armed & RING_CHIMED) {
            riftwild_den_armed &= (u8)~RING_CHIMED;
            if (ring_here() != 0xFF) {
                glint();
                hud_show_word(NW_SCOUT);
            }
        }
        return;
    }
    // Per loop pass, as the den tick counts (a VBlank count could sit on
    // one phase of a steady 2-frame pass and never reach 0).
    if (((u8)loop_frame_counter & 7) || ring_claimed()) return;
    if (run_state.world_screen == RIFT_HIDDEN_SCREEN_BASE + 2) {
        if (!heart_waiting())
            run_state.stage_perks |= RIFT_HIDDEN_RING_CLAIM_BIT;
        return;
    }
    if (run_state.world_screen != RIFT_HIDDEN_SCREEN_BASE + 1 || gate_open()
        || enemy_count()) return;
    live_set(ROOM_W - 1, 8, BGT_DOOR, BGPAL_DOOR);
    live_set(ROOM_W - 1, 9, BGT_DOOR, BGPAL_DOOR);
    sfx_play(SFX_CLEAR);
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
        run_state_note_room_visit();
    }
    // #1087: tag the bodies this room generated; only their deaths count.
    run_state_mark_room_bodies();
}

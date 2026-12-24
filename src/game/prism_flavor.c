#pragma bank 20
// Cold placement for the Prism Toggle court. Kept out of bank 19 so the
// live chamber code (prepare, strike, tick, inmate pen) still fits.
#include <gb/gb.h>

#include "content.h"
#include "game/dungeon_director.h"
#include "game/enemy_ai.h"
#include "game/entity.h"
#include "game/player.h"
#include "game/prism_toggle.h"
#include "game/puzzle.h"
#include "game/room.h"
#include "game/run_state.h"
#include "game/stat_curve.h"
#include "render/tiles.h"

static u8 prism_inmate_ok(u8 id) {
    return (u8)(id == ENEMY_BLUE_CRAWLER
        || id == ENEMY_SKELETON
        || id == ENEMY_ORC
        || id == ENEMY_ROPE
        || id == ENEMY_SHARD_CRAB
        || id == ENEMY_BOG_TOAD
        || id == ENEMY_ECHO_GUARD);
}

// The first gold cell has a full 2x2 floor directly above it in
// every template. Reserve that stand for the goal sentinel.
static void prism_mark_goal_pocket(void) {
    u8 x, y;
    prism_inmate_tx = 0xFF;
    for (y = 0; y < PRISM_H; ++y)
        for (x = 0; x < PRISM_W; ++x)
            if (prism_class[y][x] == PRISM_CLASS_GOAL) {
                prism_inmate_tx = PRISM_X0 + 2*x;
                prism_inmate_ty = PRISM_Y0 + 2*y - 2;
                return;
            }
}

static u8 prism_body_in_chamber(u8 idx) {
    i16 x, y;
    u8 x0, y0, x1, y1;
    x = FIX8_TO_INT(entities[idx].x);
    y = FIX8_TO_INT(entities[idx].y);
    x0 = (u8)(x >> 3); y0 = (u8)(y >> 3);
    x1 = (u8)((x + 15) >> 3); y1 = (u8)((y + 15) >> 3);
    if (x1 < PRISM_X0 || x0 > (u8)(PRISM_X0 + 2*PRISM_W - 1)) return 0;
    if (y1 < PRISM_Y0 || y0 > (u8)(PRISM_Y0 + 2*PRISM_H - 1)) return 0;
    return 1;
}

static u8 prism_floor_2x2(u8 tx, u8 ty) {
    u8 x, y, t;
    if ((u8)(tx + 1) >= ROOM_WIDE_W_TILES || (u8)(ty + 1) >= ROOM_WIDE_H_TILES) return 0;
    for (y = ty; y <= (u8)(ty + 1); ++y) {
        for (x = tx; x <= (u8)(tx + 1); ++x) {
            t = room_tile_at_px((i16)x * 8, (i16)y * 8);
            if (t != BGT_FLOOR && t != BGT_FLOOR2 && t != BGT_FLOOR3
                && t != BGT_GRASS && t != BGT_PATH)
                return 0;
        }
    }
    return 1;
}

static u8 prism_site_free(u8 tx, u8 ty) {
    i16 px = (i16)tx * 8, py = (i16)ty * 8;
    i16 dx, dy;
    u8 i;
    dx = (i16)(px - player.x); if (dx < 0) dx = (i16)-dx;
    dy = (i16)(py - player.y); if (dy < 0) dy = (i16)-dy;
    if (dx < 24 && dy < 24) return 0;
    for (i = 0; i < MAX_ENTITIES; ++i) {
        i16 ex, ey;
        if (!(entities[i].flags & EF_ACTIVE)
            || entities[i].type != ENT_ENEMY) continue;
        ex = FIX8_TO_INT(entities[i].x);
        ey = FIX8_TO_INT(entities[i].y);
        dx = (i16)(ex - px); if (dx < 0) dx = (i16)-dx;
        dy = (i16)(ey - py); if (dy < 0) dy = (i16)-dy;
        if (dx < 16 && dy < 16) return 0;
    }
    return 1;
}

static u8 prism_pick_inmate(void) {
    u8 n, id;
    for (n = 0; n < 8; ++n) {
        id = dungeon_director_pick_stage_enemy(run_state.bosses_beaten);
        if (prism_inmate_ok(id)) return id;
    }
    return ENEMY_BLUE_CRAWLER;
}

void prism_place_flavor_guards(void) BANKED {
    static const u8 ring_x[12] = {
        1, 8, 27, 1, 27, 1, 27, 1, 8, 27, 16, 20
    };
    static const u8 ring_y[12] = {
        1, 1, 1, 7, 7, 18, 18, 27, 27, 27, 1, 27
    };
    // Place a mobile nuisance on each approach. These four positions
    // are away from the doors and switches in both mirrored layouts.
    static const u8 guard_x[] = { 7, 21, 7, 21 };
    static const u8 guard_y[] = { 8, 20, 20, 8 };
    u8 i, ring, target, start, tries, idx, tx, ty, id, ordinal;
    prism_inmate_idx = 0xFF;
    prism_mark_goal_pocket();
    // Remove procgen bodies that landed inside the carved chamber so they
    // cannot occupy an orb pocket or sit under a wall. entity_kill keeps
    // entity_enemy_count honest (the old flags=0 path did not).
    for (i = 0; i < MAX_ENTITIES; ++i) {
        if (!(entities[i].flags & EF_ACTIVE)
            || entities[i].type != ENT_ENEMY) continue;
        if (prism_body_in_chamber(i)) entity_kill(i);
    }
    if (prism_inmate_tx != 0xFF) {
        id = prism_pick_inmate();
        idx = enemy_spawn(id, prism_inmate_tx, prism_inmate_ty);
        if (idx != 0xFF) {
            dungeon_director_configure_initial(idx, 0);
            prism_inmate_idx = idx;
        }
    }
    ring = 0;
    for (i = 0; i < MAX_ENTITIES; ++i) {
        if (!(entities[i].flags & EF_ACTIVE)
            || entities[i].type != ENT_ENEMY) continue;
        if (i == prism_inmate_idx) continue;
        if (!prism_body_in_chamber(i)) ring++;
    }
    if (room_puzzle_locked) {
        for (i = 0; i < 4; ++i) {
            tx = guard_x[i];
            ty = guard_y[i];
            if (RUN_IS_EASY() && i >= 2) break;
            if (entity_enemy_count >= PRISM_SPAWN_ROOM_CAP) break;
            if (PRISM_CLASS(tx, ty) != PRISM_CLASS_NONE ||
                !prism_floor_2x2(tx, ty) || !prism_site_free(tx, ty)) continue;
            idx = enemy_spawn(i & 1 ? ENEMY_ROPE : ENEMY_BLUE_CRAWLER, tx, ty);
            if (idx != 0xFF) dungeon_director_configure_initial(idx, ring + i);
        }
    }
    // Intended puzzle-room band was 3/4 (+1 from Stage 4). The chamber carve
    // used to cull most of that pack. Restore a slightly denser apron and
    // keep the inmate extra.
    target = (u8)((RUN_IS_EASY() ? 4 : 5)
        + (run_state.bosses_beaten >= 3 ? 1 : 0));
    start = (u8)((u8)run_state.run_seed
        + run_state.room_counter
        + (u8)(run_state.bosses_beaten << 1));
    while (start >= 12) start = (u8)(start - 12);
    tries = 0;
    ordinal = ring;
    while (ring < target && tries < 12
           && entity_enemy_count < PRISM_SPAWN_ROOM_CAP) {
        tx = ring_x[(u8)(start + tries) % 12];
        ty = ring_y[(u8)(start + tries) % 12];
        tries++;
        if (!prism_floor_2x2(tx, ty) || !prism_site_free(tx, ty)) continue;
        id = dungeon_director_pick_stage_enemy(run_state.bosses_beaten);
        idx = enemy_spawn(id, tx, ty);
        if (idx == 0xFF) continue;
        dungeon_director_configure_initial(idx, ordinal);
        ordinal++;
        ring++;
    }
}


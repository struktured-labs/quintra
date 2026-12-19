#pragma bank 51   /* pinned: banks 1-31 are full; 49 (harkstone.c) too */
// Harkstone's boss bar v2 pieces (#1578). See harkstone_bar.h and
// docs/superpowers/specs/2026-12-19-boss-bar-v2.md.
#include <gb/gb.h>

#include "core/rng.h"
#include "core/types.h"
#include "game/boss_doom.h"
#include "game/boss_floor.h"
#include "game/enemy_ai.h"
#include "game/entity.h"
#include "game/harkstone.h"
#include "game/harkstone_bar.h"
#include "game/player.h"
#include "game/room.h"
#include "game/run_state.h"
#include "render/harkstone_gen.h"
#include "render/tiles.h"
#include "generated/enemies.h"

static const u8 anchor_x[HK_WELLS] = HK_ANCHOR_X;
static const u8 anchor_y[HK_WELLS] = HK_ANCHOR_Y;
static const u8 well_tx[HK_WELLS] = HK_WELL_TX;
static const u8 well_ty[HK_WELLS] = HK_WELL_TY;
static const u8 pylon_tx[HK_PYLONS] = HK_PYLON_TX;
static const u8 pylon_ty[HK_PYLONS] = HK_PYLON_TY;

u8 hk_bar_standing(void) BANKED {
    u8 p, n = 0;
    for (p = 0; p < HK_PYLONS; ++p)
        if (hk_pylon[p] == PYLON_UP || hk_pylon[p] == PYLON_TUNED) n++;
    return n;
}

u8 hk_bar_tuned(void) BANKED {
    u8 p, n = 0;
    for (p = 0; p < HK_PYLONS; ++p)
        if (hk_pylon[p] == PYLON_TUNED) n++;
    return n;
}

u8 hk_bar_safe(u8 w) BANKED {
    u8 p, k, untuned = 0;
    for (p = 0; p < HK_PYLONS; ++p)
        if (hk_pylon[p] == PYLON_TUNED) {
            hk_pylon[p] = PYLON_UP;
            untuned |= (u8)(1 << p);
        }
    // The two empty wells are deep in the rock: the light cannot reach them.
    for (k = 0; k < HK_WELLS; ++k)
        if (k != w)
            boss_doom_safe(well_tx[k], well_ty[k], HK_W,
                (u8)(well_ty[k] + HK_H > 16 ? 16 - well_ty[k] : HK_H));
    return untuned;
}

// A 2x2 crystal cell is fair if it is inside the walls, clear of every
// well's stone and every pylon, and (west of the east chamber) walkable.
static u8 geode_ok(u8 tx, u8 ty) {
    u8 k, x, y;
    if (tx < 1 || tx > 25 || ty < 1 || ty > 14) return 0;
    for (k = 0; k < HK_WELLS; ++k)
        if ((u8)(tx + 1 - well_tx[k]) < (u8)(HK_W + 1)
            && (u8)(ty + 1 - well_ty[k]) < (u8)(HK_H + 1)) return 0;
    for (k = 0; k < HK_PYLONS; ++k)
        if ((u8)(tx + 1 - pylon_tx[k]) < 3 && (u8)(ty + 1 - pylon_ty[k]) < 3) return 0;
    for (y = ty; y < (u8)(ty + 2); ++y)
        for (x = tx; x < (u8)(tx + 2); ++x)
            if (x < ROOM_W && !room_tile_walkable(room_tilemap[y][x])) return 0;
    return 1;
}

void hk_bar_geode_rain(void) BANKED {
    u8 k, n = 0;
    u8 hx = (u8)((u8)(player.x + 8) >> 3), hy = (u8)((u8)(player.y + 12) >> 3);
    if (hx) hx--;
    if (geode_ok(hx, hy)
        && boss_floor_add(BF_COMET, hx, hy, 2, 2, HK_GEODE_WARN, HK_GEODE_LIVE) != 0xFF) n++;
    for (k = 0; k < 8 && n < 3; ++k) {
        u8 tx = (u8)(1 + rng_next_u8() % 25u), ty = (u8)(1 + rng_next_u8() % 14u);
        if (geode_ok(tx, ty)
            && boss_floor_add(BF_COMET, tx, ty, 2, 2, HK_GEODE_WARN, HK_GEODE_LIVE) != 0xFF) n++;
    }
}

void hk_bar_shardlings(u8 real_well) BANKED {
    u8 i, k, alive = 0;
    entity_t *e = entities;
    for (i = 0; i < MAX_ENTITIES; ++i, ++e)
        if (e->type == ENT_ENEMY && (e->flags & EF_ACTIVE)
            && e->ai_data[0] != ENEMY_STONE_SENTINEL) alive++;
    if (alive >= 2) return;
    tiles_load_shard_crab_sprite();
    for (k = 0; k < HK_WELLS && alive < 2; ++k) {
        u8 x = (u8)(anchor_x[k] + 8), y = (u8)(anchor_y[k] + 40);
        i16 dx = (i16)x - player.x, dy = (i16)y - player.y;
        u8 idx;
        if (k == real_well) continue;
        if (dx > -32 && dx < 32 && dy > -32 && dy < 32) continue;
        idx = enemy_spawn(ENEMY_SHARD_CRAB, (u8)(x >> 3), (u8)(y >> 3));
        if (idx == 0xFF) break;
        entities[idx].hp = RUN_IS_EASY() ? 4 : 8;
        fx_spawn(SPR_SHIELD_AURA, 2, x, y, 24);
        alive++;
    }
}

void hk_bar_clear_adds(void) BANKED {
    u8 i;
    entity_t *e = entities;
    for (i = 0; i < MAX_ENTITIES; ++i, ++e)
        if (e->type == ENT_ENEMY && (e->flags & EF_ACTIVE)
            && e->ai_data[0] == ENEMY_SHARD_CRAB) {
            fx_spawn(SPR_FX_IMPACT, 2, e->x, e->y, 10);
            entity_kill(i);
        }
}

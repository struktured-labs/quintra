#pragma bank 10

#include <gb/gb.h>

#include "core/types.h"
#include "game/cache_court.h"
#include "game/entity.h"
#include "game/late_miniboss.h"
#include "game/player.h"
#include "game/procgen_spawn.h"
#include "game/room.h"
#include "game/run_state.h"
#include "game/trap_magma.h"
#include "game/trap_drift.h"
#include "content.h"
#include "game/procgen.h"
#include "game/trap_hazards.h"

static u8 enemy_spawn_position_clear(entity_t *e, i16 x, i16 y) {
    u8 id = e->ai_data[0];
    u8 ext_x, ext_y;
    if (id == ENEMY_BLUE_CRAWLER || id == ENEMY_HORNET
        || id == ENEMY_SKELETON || id == ENEMY_GLOAM_LEECH
        || id == ENEMY_RIFT_CANTOR || id >= ENEMY_FACET_RAM)
        // The hero's pose test, without the hero-only floor (#1415).
        return room_player_position_clear(x, y)
            && !trap_monster_floor_blocked(x, y);

    ext_x = ((e->hitbox >> 4) >= 10) ? 14 : 6;
    ext_y = ((e->hitbox & 0x0F) >= 10) ? 14 : 6;
    // Flutterbat's authored flight contract is always a full 16px square,
    // independently of its deliberately tiny contact hurtbox.
    if (id == ENEMY_FLUTTERBAT) ext_x = ext_y = 14;
    if (x < 8 || y < 8
        || x + ext_x >= (i16)room_world_width
        || y + ext_y >= (i16)room_world_height) return 0;
    return room_tile_walkable(room_tile_at_px(x + 1, y + 1))
        && room_tile_walkable(room_tile_at_px(x + ext_x, y + 1))
        && room_tile_walkable(room_tile_at_px(x + 1, y + ext_y))
        && room_tile_walkable(room_tile_at_px(x + ext_x, y + ext_y));
}

// Authored anchors describe encounter composition, not permission to overlap
// later stage scenery. Validate each complete champion-sized body, then peel
// outward in deterministic tile rings if a biome pillar occupies that site.
// This is generation-time only, so the cold collision calls never tax play.
// Each ring is tried top row first; with down set, bottom row first, so
// the cell one tile below beats the cell one tile above (#2045).
static void place_wide_enemy_clear_dir(entity_t *e, i16 px, i16 py, i8 down) {
    i8 radius, dx, dy, ry;
    if (enemy_spawn_position_clear(e, px, py)) {
        e->x = FIX8(px); e->y = FIX8(py);
        return;
    }
    for (radius = 1; radius <= 8; ++radius) {
        for (ry = (i8)-radius; ry <= radius; ++ry) {
            dy = down ? (i8)-ry : ry;
            for (dx = (i8)-radius; dx <= radius; ++dx) {
                i8 ax = dx < 0 ? (i8)-dx : dx;
                i8 ay = dy < 0 ? (i8)-dy : dy;
                i16 nx, ny;
                if ((i8)(ax + ay) != radius) continue;
                nx = px + (i16)dx * 8;
                ny = py + (i16)dy * 8;
                if (enemy_spawn_position_clear(e, nx, ny)) {
                    e->x = FIX8(nx); e->y = FIX8(ny);
                    return;
                }
            }
        }
    }
    // The central cross is carved body-wide in every scrolling court.
    if (enemy_spawn_position_clear(e, player.x, player.y)) {
        e->x = FIX8(player.x); e->y = FIX8(player.y);
    } else {
        e->x = FIX8(120); e->y = FIX8(64);
    }
}

static void place_wide_enemy_clear(entity_t *e, i16 px, i16 py) {
    place_wide_enemy_clear_dir(e, px, py, 0);
}

void procgen_settle_spawn(u8 idx) BANKED {
    entity_t *e = &entities[idx];
    i16 px = FIX8_TO_INT(e->x), py = FIX8_TO_INT(e->y);
    if (!enemy_spawn_position_clear(e, px, py))
        place_wide_enemy_clear(e, px, py);
}

void procgen_settle_spawn_down(u8 idx) BANKED {
    entity_t *e = &entities[idx];
    i16 px = FIX8_TO_INT(e->x), py = FIX8_TO_INT(e->y);
    if (!enemy_spawn_position_clear(e, px, py))
        place_wide_enemy_clear_dir(e, px, py, 1);
}

u8 procgen_spawn_clear(u8 idx) BANKED {
    entity_t *e = &entities[idx];
    return enemy_spawn_position_clear(e, FIX8_TO_INT(e->x), FIX8_TO_INT(e->y));
}

void procgen_repair_enemy_spawns(void) BANKED {
    u8 idx;
    for (idx = 0; idx < MAX_ENTITIES; ++idx) {
        entity_t *e = &entities[idx];
        i16 px, py;
        if (!(e->flags & EF_ACTIVE) || e->type != ENT_ENEMY) continue;
        px = FIX8_TO_INT(e->x);
        py = FIX8_TO_INT(e->y);
        if (!enemy_spawn_position_clear(e, px, py))
            place_wide_enemy_clear(e, px, py);
    }
    procgen_ensure_required_warden();
    // Late stages swap the Warden Sentinel for a table-driven 32x32 body.
    late_miniboss_convert();
    // Stages 7-9 convert a 6x6 Bellwarden: settle the 15x15 core it became
    // with the same clearance rule as every other wide spawn (#1282).
    if (late_mb_live) {
        entity_t *e = &entities[(u8)(late_mb_live - 1)];
        i16 px = FIX8_TO_INT(e->x), py = FIX8_TO_INT(e->y);
        if (!enemy_spawn_position_clear(e, px, py))
            place_wide_enemy_clear(e, px, py);
    }
    // Drift lanes (#1381) go down last, once every spawn is settled: a lane
    // is walkable, so a repair above could move a body onto one, and no
    // lane may start under an enemy. Every room build runs this after
    // stage_event_prepare_room (the traps and the magma swells).
    cache_court_clear_doorway();   // #1820, the Farfold Cache only
    trap_drift_prepare();
}

// Twenty non-overlapping, body-valid anchors span the central cross and both
// guaranteed-open distant aprons. Late Normal districts can reach 18 bodies,
// so a 16-slot table made the final two silently stack on earlier monsters.
// Steps 1/3/7/9 are each coprime with 20: every formation visits every anchor
// exactly once without consuming or perturbing combat RNG.
// Anchors 7 and 8 stand at y = 48, below row 5: the Dungeon Law lays its wall
// on row 5, x 21..27 (dungeon_law.c), after this. At y = 40 a body there was
// repaired one tile up, into the side hall's alcove (rows 3-4), which the
// wall and an Inner-district pillar pair can close to an 8px slit: a sealed
// room's last Fold Star sat there out of every lane (#2037).
void procgen_place_wide_enemies(u8 formation) BANKED {
    static const u8 spawn_x[20] = {
        72, 72, 72, 24, 120, 176, 216, 176, 216, 120,
        168, 216, 192, 224, 192, 224, 72, 72, 144, 192,
    };
    static const u8 spawn_y[20] = {
        24, 112, 200, 64, 64, 64, 64, 48, 48, 152,
        152, 152, 200, 200, 224, 224, 176, 224, 160, 160,
    };
    static const u8 steps[4] = { 1, 3, 7, 9 };
    u8 idx;
    u8 sector = (u8)run_state.run_seed;
    u8 step = steps[formation & 3];
    while (sector >= 20) sector = (u8)(sector - 20);
    for (idx = 0; idx < MAX_ENTITIES; ++idx) {
        if (!(entities[idx].flags & EF_ACTIVE)
            || entities[idx].type != ENT_ENEMY) continue;
        place_wide_enemy_clear(&entities[idx], spawn_x[sector], spawn_y[sector]);
        sector = (u8)(sector + step);
        if (sector >= 20) sector = (u8)(sector - 20);
    }
}

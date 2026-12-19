#pragma bank 33
// Banks 1-31 are full; new files live in bank 32 and up.
//
// Note crawlers (#316): unkillable hazards that roam an unsolved note-plate
// room (rune phrase or Aether Lattice switch row) from Stage 3 on, so the
// phrase has to be played under pressure. struktured's ruling, 2026-12-07:
//   * 1 crawler on Stages 3-4 (and 6), 2 from Stage 7 and in the post-win
//     descent; none on Stage 5, whose live Mire Spore owns the Bubble's
//     OBJ slot 78 (and Easy still caps the touch at a half-heart);
//   * half the champion's walking speed (1 px every other frame);
//   * contact costs one heart and locks A for ~45 frames (DISARM);
//   * shots pass through; it cannot be killed;
//   * it never stands on a note plate, and it leaves once the notes solve.
// Movement: a straight line; on hitting a wall it turns and follows that
// wall (left-hand rule) until the wall ends; when it sees the champion along
// a clear row or column (within 96 px) it charges along that line until
// something blocks it.
//
// Body: an ENEMY_BUBBLE tagged ENEMY_AUX_BUBBLE_IMMORTAL, so room-clear,
// unseal and rooms_cleared already ignore it, plus the crawler tag in
// ai_data[5]. state: bits 0-1 heading (N E S W), bit 2 charging.
// ai_data[4]: wall hug (0 roam, else consecutive left turns + 1).

#include <gb/gb.h>

#include "core/types.h"
#include "game/enemy_ai.h"
#include "game/enemy_bubble.h"
#include "game/entity.h"
#include "game/note_crawler.h"
#include "game/player.h"
#include "game/puzzle.h"
#include "game/room.h"
#include "game/run_state.h"
#include "render/tiles.h"

u8 enemy_spawn(u8 enemy_content_id, u8 tile_x, u8 tile_y) BANKED;

#define CRAWL_CHARGE 0x04
#define CRAWL_SIGHT  96

static const i8 crawl_dx[4] = { 0, 1, 0, -1 };
static const i8 crawl_dy[4] = { -1, 0, 1, 0 };

u8 note_crawler_notes_open(void) BANKED {
    if (room_puzzle_kind == PUZZLE_RUNE_SEQUENCE) return room_puzzle_locked;
    if (room_puzzle_kind == PUZZLE_PHASE_SWITCH)
        return (run_state.dungeon_phase & room_puzzle_phase_bit) ? 0 : 1;
    return 0;
}

// Stage = bosses_beaten % 9 (the post-win descent wraps the nine stages).
// Toxic Mire (stage index 4) keeps its Mire Spore in the shared OBJ slot.
u8 note_crawler_count_for_stage(u8 bosses_beaten) BANKED {
    u8 stage = (u8)(bosses_beaten % 9);
    if (bosses_beaten < 2 || stage == 4) return 0;
    return (bosses_beaten >= 9 || stage >= 6) ? 2 : 1;
}

static u8 plate_at(i16 px, i16 py) {
    return RUNE_IS_PLATE_TILE(room_tile_at_px(px, py));
}

// A 6x6 body at (x, y) touching any note plate.
static u8 on_plate(i16 x, i16 y) {
    return plate_at(x + 1, y + 1) || plate_at(x + 6, y + 1)
        || plate_at(x + 1, y + 6) || plate_at(x + 6, y + 6);
}

// Plates are walls -- unless something already shoved the crawler onto one
// (a Will pylon, a spawn repair); then any step is allowed so it can leave.
static u8 crawl_step(entity_t *e, u8 dir) {
    i8 dx = crawl_dx[dir], dy = crawl_dy[dir];
    i16 x = FIX8_TO_INT(e->x), y = FIX8_TO_INT(e->y);
    if (on_plate((i16)(x + dx), (i16)(y + dy)) && !on_plate(x, y))
        return 0;
    return enemy_try_step(e, dx, dy);
}

// Can the step `dir` be taken? Probe without moving.
static u8 crawl_open(entity_t *e, u8 dir) {
    ppos_t x = e->x, y = e->y;
    u8 ok = crawl_step(e, dir);
    e->x = x;
    e->y = y;
    return ok;
}

// Heading toward the champion along a clear row or column, or 0xFF.
static u8 sight_dir(const entity_t *e) {
    i16 ex = (i16)(FIX8_TO_INT(e->x) + 3), ey = (i16)(FIX8_TO_INT(e->y) + 3);
    i16 px = (i16)((i16)player.x + 8), py = (i16)((i16)player.y + 10);
    i16 dx = (i16)(px - ex), dy = (i16)(py - ey);
    i16 adx = dx < 0 ? (i16)-dx : dx, ady = dy < 0 ? (i16)-dy : dy;
    u8 dir;
    i16 sx = 0, sy = 0, n;
    if (ady <= 6 && adx <= CRAWL_SIGHT) {
        dir = dx > 0 ? 1 : 3;
        sx = dx > 0 ? 8 : -8;
        n = (i16)(adx >> 3);
    } else if (adx <= 6 && ady <= CRAWL_SIGHT) {
        dir = dy > 0 ? 2 : 0;
        sy = dy > 0 ? 8 : -8;
        n = (i16)(ady >> 3);
    } else {
        return 0xFF;
    }
    while (n-- > 0) {
        ex = (i16)(ex + sx);
        ey = (i16)(ey + sy);
        if (!room_tile_walkable(room_tile_at_px(ex, ey))) return 0xFF;
    }
    return dir;
}

void note_crawler_tick(entity_t *e, u8 idx) BANKED {
    u8 dir = (u8)(e->state & 3);
    u8 charge = (u8)(e->state & CRAWL_CHARGE);
    u8 seen;

    if (!note_crawler_notes_open()) {
        // The phrase is played: the hazard bows out with a puff.
        fx_spawn(SPR_FX_IMPACT, 6, FIX8_TO_INT(e->x), FIX8_TO_INT(e->y), 12);
        entity_kill(idx);
        return;
    }
    if (e->ai_data[BUBBLE_DEFLECT_CD]) e->ai_data[BUBBLE_DEFLECT_CD]--;
    e->palette = (entity_anim_counter & 8) ? 4 : 6;

    if (!charge && (entity_anim_counter & 3) == 0) {
        seen = sight_dir(e);
        if (seen != 0xFF) {
            dir = seen;
            charge = CRAWL_CHARGE;
            e->ai_data[4] = 0;
        }
    }
    // Half the champion's walking speed.
    if (entity_anim_counter & 1) goto done;

    if (!charge && e->ai_data[4]) {
        // Following a wall on the left: turn into it where it ends. Two
        // corners in a row with no wall between means it was lost.
        u8 left = (u8)((dir + 3) & 3);
        if (crawl_open(e, left)) {
            if (++e->ai_data[4] > 2) {
                e->ai_data[4] = 0;
            } else {
                dir = left;
                crawl_step(e, dir);
                goto done;
            }
        }
    }
    if (crawl_step(e, dir)) {
        if (e->ai_data[4] > 1 && !crawl_open(e, (u8)((dir + 3) & 3)))
            e->ai_data[4] = 1;   // the wall is back beside it
        goto done;
    }
    // Blocked: a charge ends, and the crawler turns to run along the wall.
    charge = 0;
    e->ai_data[4] = 1;
    dir = (u8)((dir + 1) & 3);
    if (!crawl_open(e, dir)) dir = (u8)((dir + 2) & 3);
done:
    e->state = (u8)(dir | charge);
}

// Spawn probe, core tilemap only (callers keep 1 <= tx < ROOM_W - 1 and
// 1 <= ty < ROOM_H - 1): open floor with no note plate on any side. Wide
// rooms' outer cells go through a slow streamed lookup, and the plates are
// always authored in the 20x17 core, so the scan never leaves it.
static u8 crawl_cell_ok(u8 tx, u8 ty) {
    return room_tile_walkable((u8)(room_tilemap[ty][tx] & 0x7F))
        && !RUNE_IS_PLATE_TILE(room_tilemap[ty][tx] & 0x7F)
        && !RUNE_IS_PLATE_TILE(room_tilemap[ty][tx - 1] & 0x7F)
        && !RUNE_IS_PLATE_TILE(room_tilemap[ty][tx + 1] & 0x7F)
        && !RUNE_IS_PLATE_TILE(room_tilemap[ty - 1][tx] & 0x7F)
        && !RUNE_IS_PLATE_TILE(room_tilemap[ty + 1][tx] & 0x7F);
}

static u8 crawl_dist(u8 a, u8 b) { return a > b ? (u8)(a - b) : (u8)(b - a); }

// Large rooms only animate bodies inside the camera, so crawlers start in a
// ring 3-6 cells around the plates' centre -- where the phrase is played --
// as far from the champion as that ring allows (at least 7 cells by
// Manhattan distance), and two crawlers start at least 4 cells apart.
void note_crawler_room_prepare(void) BANKED {
    u8 want, have = 0, i, tx, ty, tw, th, cx, cy, bx = 0, by = 0, ptx, pty;
    u8 fx = 0xFF, fy = 0xFF, best, d, r;
    u16 sx = 0, sy = 0;
    if (run_state.world_mode || !PUZZLE_KIND_HAS_NOTES(room_puzzle_kind)
        || !room_rune_count || !note_crawler_notes_open())
        return;
    want = note_crawler_count_for_stage(run_state.bosses_beaten);
    for (i = 0; i < MAX_ENTITIES; ++i)
        if ((entities[i].flags & EF_ACTIVE) && ENEMY_IS_NOTE_CRAWLER(&entities[i]))
            have++;
    if (have >= want) return;
    for (i = 0; i < room_rune_count; ++i) {
        sx += room_rune_x[i];
        sy += room_rune_y[i];
    }
    cx = (u8)(sx / room_rune_count);
    cy = (u8)(sy / room_rune_count);
    tw = ROOM_W;
    th = ROOM_H;
    ptx = (u8)(((u16)player.x + 8) >> 3);
    pty = (u8)(((u16)player.y + 12) >> 3);
    tiles_load_bubble_sprite();
    while (have < want) {
        best = 0;
        for (ty = 1; ty + 1 < th; ++ty) {
            if (crawl_dist(ty, cy) > 6) continue;
            for (tx = 1; tx + 1 < tw; ++tx) {
                r = crawl_dist(tx, cx);
                if (r > 6) continue;
                if (r < 3 && crawl_dist(ty, cy) < 3) continue;
                d = (u8)(crawl_dist(tx, ptx) + crawl_dist(ty, pty));
                if (d < 7 || d <= best) continue;
                if (fx != 0xFF && crawl_dist(tx, fx) + crawl_dist(ty, fy) < 4)
                    continue;
                if (!crawl_cell_ok(tx, ty)) continue;
                // #1629: a Bubble id (44 >= ENEMY_FACET_RAM) steps by the
                // hero's pose rule (ground_navigation_enemy), so the cell
                // must pass it too. Stage-6 room 118 put a crawler at tile
                // (3, 14): floor, but a pose there overlaps the pillar east
                // of it, so every 1 px step was refused and it never moved.
                if (!room_player_position_clear((i16)(tx << 3), (i16)(ty << 3)))
                    continue;
                best = d;
                bx = tx;
                by = ty;
            }
        }
        if (!best) return;
        i = enemy_spawn(ENEMY_BUBBLE, bx, by);
        if (i >= MAX_ENTITIES) return;
        entities[i].ai_data[2] = ENEMY_AUX_BUBBLE_IMMORTAL;
        entities[i].ai_data[5] = ENEMY_AUX_NOTE_CRAWLER;
        entities[i].ai_data[4] = 0;
        entities[i].damage = NOTE_CRAWLER_DAMAGE;
        // Head back toward the plates along the longer axis.
        entities[i].state = (crawl_dist(bx, cx) >= crawl_dist(by, cy))
            ? (bx < cx ? 1 : 3) : (by < cy ? 2 : 0);
        fx = bx;
        fy = by;
        have++;
    }
}

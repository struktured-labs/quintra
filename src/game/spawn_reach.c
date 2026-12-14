#pragma bank 11
#include <gb/gb.h>

#include "core/types.h"
#include "game/player.h"
#include "game/pickup.h"
#include "game/room.h"
#include "game/entity.h"
#include "game/enemy_ai.h"
#include "game/spawn_reach.h"
#include "render/tiles.h"

// This runs hundreds of times while flooding one generated room. Calling the
// bank-1 gameplay predicate from this cold bank for every footprint tile
// used to cross the far-call trampoline thousands of times and accounted for
// most of the visible pause before a room slide. Keep the exact predicate
// local to the generator's reachability pass; the live collision path retains
// room_tile_walkable() as its authoritative entry point.
//
// The predicates are one table, indexed by the tile id without its flood
// mark (bit 7): a chain of compares per footprint tile was most of the
// flood's cost on a Riftwild seam (#755). Bit 0 is walkable, bit 1 a prop
// that blocks the full 16px body.
#define SPAWN_WALK 1
#define SPAWN_TALL 2
static const u8 spawn_tile_flags[128] = {
    [BGT_FLOOR] = SPAWN_WALK, [BGT_FLOOR2] = SPAWN_WALK,
    [BGT_FLOOR3] = SPAWN_WALK, [BGT_GRASS] = SPAWN_WALK,
    [BGT_PATH] = SPAWN_WALK, [BGT_WILD_FLOWER] = SPAWN_WALK,
    [BGT_RUBBLE] = SPAWN_WALK, [BGT_DOOR] = SPAWN_WALK,
    [BGT_SPIKES] = SPAWN_WALK, [BGT_SWITCH] = SPAWN_WALK,
    [BGT_PORTAL] = SPAWN_WALK,
    // BGT_COLOSSUS_VOID..BGT_COLOSSUS_HORN
    [BGT_COLOSSUS_VOID + 0] = SPAWN_WALK,
    [BGT_COLOSSUS_VOID + 1] = SPAWN_WALK,
    [BGT_COLOSSUS_VOID + 2] = SPAWN_WALK,
    [BGT_COLOSSUS_VOID + 3] = SPAWN_WALK,
    [BGT_COLOSSUS_VOID + 4] = SPAWN_WALK,
    [BGT_COLOSSUS_VOID + 5] = SPAWN_WALK,
    [BGT_COLOSSUS_VOID + 6] = SPAWN_WALK,
    [BGT_COLOSSUS_VOID + 7] = SPAWN_WALK,
    [BGT_COLOSSUS_VOID + 8] = SPAWN_WALK,
    [HUD_COIN] = SPAWN_WALK,
    [HUD_DIGIT_0 + 0] = SPAWN_WALK, [HUD_DIGIT_0 + 1] = SPAWN_WALK,
    [HUD_DIGIT_0 + 2] = SPAWN_WALK, [HUD_DIGIT_0 + 3] = SPAWN_WALK,
    [HUD_DIGIT_0 + 4] = SPAWN_WALK, [HUD_DIGIT_0 + 5] = SPAWN_WALK,
    [HUD_DIGIT_0 + 6] = SPAWN_WALK, [HUD_DIGIT_0 + 7] = SPAWN_WALK,
    [HUD_DIGIT_0 + 8] = SPAWN_WALK, [HUD_DIGIT_0 + 9] = SPAWN_WALK,
    [BGT_PILLAR] = SPAWN_TALL, [BGT_BLOCK] = SPAWN_TALL,
    [BGT_BLOCK_TR] = SPAWN_TALL, [BGT_BLOCK_BL] = SPAWN_TALL,
    [BGT_BLOCK_BR] = SPAWN_TALL,
};
// The table spells the Colossus span out; fail the build if it moves.
typedef char spawn_colossus_span[
    (BGT_COLOSSUS_HORN - BGT_COLOSSUS_VOID == 8) ? 1 : -1];
#define SPAWN_FLAGS(t) spawn_tile_flags[(u8)((t) & 0x7F)]

static u8 spawn_tile_walkable(u8 t) {
    return SPAWN_FLAGS(t) & SPAWN_WALK;
}

// Enemy placement intentionally retains its established feet-space flood so
// reward hardening does not reshuffle deterministic combat layouts. Major
// treasure opts into the stricter live-body model for one cold flood.
static u8 reach_full_body;

// A marked cell is the top-left of a clear 2x2 tile footprint. Flooding this
// graph models the champion's body instead of a point: one-tile cracks may be
// connected floor mathematically while remaining impossible to traverse.
// p is the footprint's top-left tile, on row y (bounds already checked).
static u8 reach_open(const u8 *p, u8 y) {
    // The live hero has a feet-anchored walk box, but pillars and push blocks
    // collide with the complete 16px body. A floor apron immediately below
    // one of those props therefore is not a real standing cell even though
    // its 2x2 floor footprint looks open. Reward placement uses this flood;
    // omitting the upper-body row can strand one boon beneath a pillar while
    // its sibling remains collectible.
    if (reach_full_body && y
            && ((SPAWN_FLAGS(p[-ROOM_W]) | SPAWN_FLAGS(p[1 - ROOM_W]))
                & SPAWN_TALL))
        return 0;
    return SPAWN_FLAGS(p[0]) & SPAWN_FLAGS(p[1])
        & SPAWN_FLAGS(p[ROOM_W]) & SPAWN_FLAGS(p[ROOM_W + 1]) & SPAWN_WALK;
}

// Row offsets, so the flood steps pointers instead of multiplying y by 20.
static const u16 reach_row_off[ROOM_H] = {
    0, 20, 40, 60, 80, 100, 120, 140, 160, 180, 200, 220, 240, 260, 280,
    300, 320
};
#define REACH_CELL(x, y) (&room_tilemap[0][0] + reach_row_off[y] + (x))

static u8 spawn_cell_open(u8 x, u8 y) {
    if (x + 1 >= ROOM_W || y + 1 >= ROOM_H) return 0;
    return reach_open(REACH_CELL(x, y), y);
}

// A generated room has only 340 cells. Spending a small slice of otherwise
// unused WRAM on a linear flood is dramatically cheaper than rescanning the
// entire tilemap until no new cell changes (the old worst case performed
// thousands of 2x2 footprint tests before every Zelda-style slide).
// Not static: this is also the only large WRAM scratch block, and screens
// that can never overlap a room build borrow its head (see spawn_reach.h).
u16 reach_queue[ROOM_W * ROOM_H];

// The flood's own state lives in the queue's tail, which it never fills:
// at most 19 x 16 cells (608 bytes) are queued (see spawn_reach.h). Read
// and write pointers into the queue (entries are the packed (y << 8) | x
// cells), then the cell being expanded.
#define RQ_HEAD (*(u8 **)((u8 *)reach_queue + 672))
#define RQ_TAIL (*(u8 **)((u8 *)reach_queue + 674))
#define AS_RQ_HEAD _reach_queue+672
#define AS_RQ_TAIL _reach_queue+674
#define AS_RQ_P    _reach_queue+676
#define AS_RQ_X    _reach_queue+678
#define AS_RQ_Y    _reach_queue+679
// reach_flood() hard-codes the 20 x 17 room (row 20, bounds 18 and 15).
typedef char reach_flood_room_size[(ROOM_W == 20 && ROOM_H == 17) ? 1 : -1];

// The BFS, in SM83 asm (#755): pop a cell, then try its four neighbours
// with the same bounds and footprint tests as spawn_cell_open() /
// reach_open(). A queued cell is an open footprint, so x <= ROOM_W - 2 and
// y <= ROOM_H - 2: each neighbour needs only the bound on its own side
// (west x > 0, east x < ROOM_W - 2, north y > 0, south y < ROOM_H - 2).
// Each cell enters once and at most 19 x 16 are open, so the room-sized
// queue cannot overflow. Neighbour order and results match the C flood.
static void reach_flood(void) __naked {
__asm
30000$:
    ld hl,#AS_RQ_HEAD
    ld a,(hl+)
    ld h,(hl)
    ld l,a
    ld a,(#AS_RQ_TAIL)
    cp a,l
    jr nz,30010$
    ld a,(#AS_RQ_TAIL+1)
    cp a,h
    ret z
30010$:
    ld a,(hl+)
    ld (#AS_RQ_X),a
    ld c,a
    ld a,(hl+)
    ld (#AS_RQ_Y),a
    ld b,a
    ld a,l
    ld (#AS_RQ_HEAD),a
    ld a,h
    ld (#AS_RQ_HEAD+1),a
    ; cell = room_tilemap + y * 20 + x
    ld h,#0
    ld l,b
    add hl,hl
    add hl,hl
    ld d,h
    ld e,l
    add hl,hl
    add hl,hl
    add hl,de
    ld e,c
    ld d,#0
    add hl,de
    ld de,#_room_tilemap
    add hl,de
    ld a,l
    ld (#AS_RQ_P),a
    ld a,h
    ld (#AS_RQ_P+1),a
    ; west
    ld a,(#AS_RQ_X)
    or a,a
    jr z,30100$
    dec a
    ld b,a
    ld a,(#AS_RQ_Y)
    ld c,a
    ld hl,#AS_RQ_P
    ld a,(hl+)
    ld h,(hl)
    ld l,a
    dec hl
    call 32000$
30100$:
    ; east
    ld a,(#AS_RQ_X)
    cp a,#18
    jr nc,30200$
    inc a
    ld b,a
    ld a,(#AS_RQ_Y)
    ld c,a
    ld hl,#AS_RQ_P
    ld a,(hl+)
    ld h,(hl)
    ld l,a
    inc hl
    call 32000$
30200$:
    ; north
    ld a,(#AS_RQ_Y)
    or a,a
    jr z,30300$
    dec a
    ld c,a
    ld a,(#AS_RQ_X)
    ld b,a
    ld hl,#AS_RQ_P
    ld a,(hl+)
    ld h,(hl)
    ld l,a
    ld de,#-20
    add hl,de
    call 32000$
30300$:
    ; south
    ld a,(#AS_RQ_Y)
    cp a,#15
    jp nc,30000$
    inc a
    ld c,a
    ld a,(#AS_RQ_X)
    ld b,a
    ld hl,#AS_RQ_P
    ld a,(hl+)
    ld h,(hl)
    ld l,a
    ld de,#20
    add hl,de
    call 32000$
    jp 30000$

    ; Try the footprint at HL = (B, C): skip it if marked or not open,
    ; else mark it and queue (C << 8) | B. Each tile test is an inline
    ; spawn_tile_flags[tile & 0x7F] lookup (DE scratch; HL, BC kept).
32000$:
    bit 7,(hl)
    ret nz
    ld a,(#_reach_full_body)
    or a,a
    jr z,32100$
    ld a,c
    or a,a
    jr z,32100$
    push hl
    ld de,#-20
    add hl,de
    ld a,(hl+)
    and a,#0x7F
    ld de,#_spawn_tile_flags
    add a,e
    ld e,a
    adc a,d
    sub a,e
    ld d,a
    ld a,(de)
    and a,#2
    jr nz,32090$
    ld a,(hl)
    and a,#0x7F
    ld de,#_spawn_tile_flags
    add a,e
    ld e,a
    adc a,d
    sub a,e
    ld d,a
    ld a,(de)
    and a,#2
    jr nz,32090$
    pop hl
32100$:
    push hl
    ld a,(hl+)
    and a,#0x7F
    ld de,#_spawn_tile_flags
    add a,e
    ld e,a
    adc a,d
    sub a,e
    ld d,a
    ld a,(de)
    rra
    jr nc,32090$
    ld a,(hl)
    and a,#0x7F
    ld de,#_spawn_tile_flags
    add a,e
    ld e,a
    adc a,d
    sub a,e
    ld d,a
    ld a,(de)
    rra
    jr nc,32090$
    ld de,#19
    add hl,de
    ld a,(hl+)
    and a,#0x7F
    ld de,#_spawn_tile_flags
    add a,e
    ld e,a
    adc a,d
    sub a,e
    ld d,a
    ld a,(de)
    rra
    jr nc,32090$
    ld a,(hl)
    and a,#0x7F
    ld de,#_spawn_tile_flags
    add a,e
    ld e,a
    adc a,d
    sub a,e
    ld d,a
    ld a,(de)
    rra
    jr nc,32090$
    pop hl
    set 7,(hl)
    ld hl,#AS_RQ_TAIL
    ld a,(hl+)
    ld h,(hl)
    ld l,a
    ld a,b
    ld (hl+),a
    ld a,c
    ld (hl+),a
    ld a,l
    ld (#AS_RQ_TAIL),a
    ld a,h
    ld (#AS_RQ_TAIL+1),a
    ret
32090$:
    pop hl
    ret

__endasm;
}

// The high bit is free in BG tile IDs and is cleared before procgen returns.
void mark_spawn_reachable(void) BANKED {
    u8 sx = (u8)((player.x + 2) >> 3);
    u8 sy = (u8)((player.y + 8) >> 3);
    u8 *p;
    // The marker intentionally covers the compact 20x17 storage plane; the
    // extension strips live in separate arrays. A hero entering a scrolling
    // court from its true west/north neighbour can therefore begin at
    // x=224/y=224, outside this local array. Project that arrival back onto
    // the guaranteed-open central seam before flooding. The wide generator
    // carves these two body-wide axes across the entire 31x31 court, so this
    // selects the same connected component without reading beyond
    // room_tilemap. Previously local room 9's west arrival made
    // spawn_cell_open() index off the compact map, suppressed its mandatory
    // Sentinel, and left the sanctuary gate permanently locked.
    if (sy >= ROOM_H - 1) {
        sx = 9;
        sy = ROOM_H - 2;
    } else if (sx >= ROOM_W - 1) {
        sx = ROOM_W - 2;
    }
    if (!spawn_cell_open(sx, sy)) return;
    p = REACH_CELL(sx, sy);
    if (p[0] & 0x80) return;
    p[0] |= 0x80;
    reach_queue[0] = (u16)(((u16)sy << 8) | sx);
    RQ_HEAD = (u8 *)reach_queue;
    RQ_TAIL = (u8 *)(reach_queue + 1);
    reach_flood();
}

void mark_enemy_spawn_reachable(void) BANKED {
    reach_full_body = 1;
    mark_spawn_reachable();
    reach_full_body = 0;
}

void clear_spawn_reachable(void) BANKED {
    u8 x, y;
    for (y = 0; y < ROOM_H; ++y)
        for (x = 0; x < ROOM_W; ++x)
            room_tilemap[y][x] &= 0x7F;
}

static u8 reward_tile_safe(u8 tile) {
    tile &= 0x7F;
    return spawn_tile_walkable(tile) && tile != BGT_SPIKES
        && tile != BGT_PORTAL && tile != BGT_SWITCH;
}

static u8 reward_cell_reachable(u8 x, u8 y) {
    if (x + 1 >= ROOM_W || y + 1 >= ROOM_H) return 0;
    // Only the top-left body cell carries the flood mark. The four terrain
    // samples independently reject hazards that are legal movement space but
    // terrible permanent-item pedestals.
    return (room_tilemap[y][x] & 0x80)
        && reward_tile_safe(room_tilemap[y][x])
        && reward_tile_safe(room_tilemap[y][x + 1])
        && reward_tile_safe(room_tilemap[y + 1][x])
        && reward_tile_safe(room_tilemap[y + 1][x + 1]);
}

u8 snap_reward_to_reachable(i16 *px, i16 *py) BANKED {
    u8 preferred_x = (u8)(*px >> 3);
    u8 preferred_y = (u8)(*py >> 3);
    u8 best_x = 0, best_y = 0, best_distance = 0xFF;
    u8 x, y, found = 0;

    reach_full_body = 1;
    mark_spawn_reachable();
    for (y = 0; y < ROOM_H - 1; ++y) {
        for (x = 0; x < ROOM_W - 1; ++x) {
            u8 dx, dy, distance;
            if (!reward_cell_reachable(x, y)) continue;
            dx = x > preferred_x ? (u8)(x - preferred_x)
                : (u8)(preferred_x - x);
            dy = y > preferred_y ? (u8)(y - preferred_y)
                : (u8)(preferred_y - y);
            distance = (u8)(dx + dy);
            if (!found || distance < best_distance) {
                best_x = x;
                best_y = y;
                best_distance = distance;
                found = 1;
            }
        }
    }
    clear_spawn_reachable();
    reach_full_body = 0;
    if (found) {
        *px = (i16)best_x << 3;
        *py = (i16)best_y << 3;
    }
    return found;
}

void snap_major_pickup_to_reachable(u8 kind, fix8_t *x, fix8_t *y) BANKED {
    i16 px, py;
    if (kind != PICKUP_ITEM && kind != PICKUP_WEAPON
        && kind != PICKUP_RIFT_SIGIL && kind != PICKUP_FARFOLD_RELIC
        && kind != PICKUP_BOON_CHOICE) return;
    px = FIX8_TO_INT(*x);
    py = FIX8_TO_INT(*y);
    // Authored objectives and caches live in the compact storage plane. Loot
    // dropped by a reachable enemy in a wide extension is already connected;
    // projecting it back would merely move it several screens away.
    if (px >= ROOM_VIEW_W_PX || py >= ROOM_VIEW_H_PX) return;
    if (snap_reward_to_reachable(&px, &py)) {
        *x = FIX8(px);
        *y = FIX8(py);
    }
}

// Fixed miniboss bodies and escorts are placed after props have been laid
// down. A hard-coded 2x2 origin can land behind a seeded pillar ring, creating
// a sealed room with a live enemy that the player cannot reach or shoot.
// Pick the nearest champion-sized cell in the player's marked reachable
// component without consuming RNG, so procedural parity and room seeds stay
// stable.
// p is the cell's tile in room_tilemap; the scan's ranges keep the 2x2 inside
// the compact map, so the old bounds test (tx 1..ROOM_W-3, ty 1..ROOM_H-3)
// never failed and is gone with the per-cell row multiply (#1192).
static u8 escort_cell_open(const u8 *p) {
    // mark_spawn_reachable() uses bit 7 as temporary player-component
    // metadata. An escort in another open cave island can still make a
    // sealed room impossible, so its origin must carry that mark as well as
    // owning a real 2x2 walkable footprint.
    return (p[0] & 0x80)
        && room_tile_walkable((u8)(p[0] & 0x7F))
        && room_tile_walkable((u8)(p[1] & 0x7F))
        && room_tile_walkable((u8)(p[ROOM_W] & 0x7F))
        && room_tile_walkable((u8)(p[ROOM_W + 1] & 0x7F));
}

// Enemy origins are gathered once per call, into the flood queue's head
// (#1192). Testing every entity slot at every cell indexed the 28-byte entity
// struct and converted its fixed-point position 224 x 32 times, and a
// mini-boss room's Sentinel and two escorts held the old room on screen for
// 84 frames. Same test, same pick. The queue is free here: the flood that
// marked the component has returned, and the scan ends before enemy_spawn.
u8 spawn_reachable_enemy(u8 eid, u8 preferred_x, u8 preferred_y) BANKED {
    u8 *etx = (u8 *)reach_queue;
    u8 *ety = etx + MAX_ENTITIES;
    u8 tx, ty, i, n = 0, best_x = 0, best_y = 0, found = 0, best_distance = 0xFF;
    for (i = 0; i < MAX_ENTITIES; ++i) {
        i16 ex, ey;
        if (!(entities[i].flags & EF_ACTIVE) || entities[i].type != ENT_ENEMY) continue;
        ex = FIX8_TO_INT(entities[i].x);
        ey = FIX8_TO_INT(entities[i].y);
        if (ex < 0 || ey < 0) continue;
        etx[n] = (u8)((ex + 4) >> 3);
        ety[n] = (u8)((ey + 4) >> 3);
        ++n;
    }
    for (ty = 1; ty < ROOM_H - 2; ++ty) {
        const u8 *row = REACH_CELL(0, ty);
        for (tx = 1; tx < ROOM_W - 2; ++tx) {
            u8 dx, dy, distance;
            if (!escort_cell_open(row + tx)) continue;
            for (i = 0; i < n; ++i) {
                u8 x = etx[i], y = ety[i];
                if (tx < (u8)(x + 2) && (u8)(tx + 2) > x
                    && ty < (u8)(y + 2) && (u8)(ty + 2) > y) break;
            }
            if (i != n) continue;
            dx = tx > preferred_x ? (u8)(tx - preferred_x) : (u8)(preferred_x - tx);
            dy = ty > preferred_y ? (u8)(ty - preferred_y) : (u8)(preferred_y - ty);
            distance = (u8)(dx + dy);
            if (!found || distance < best_distance) {
                best_x = tx; best_y = ty; best_distance = distance; found = 1;
            }
        }
    }
    return found ? enemy_spawn(eid, best_x, best_y) : 0xFF;
}

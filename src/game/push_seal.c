#pragma bank 55
// Push Seal (stages 1-2): a crate, a gold socket and the tune between them.
//
// The route is an L: from the crate straight to a pebbled turn mark, then
// straight to the socket, 8 to 10 shoves (prepare_push in puzzle.c). Each tile of it
// is a note. A shove onto the next tile of the route plays the next note; any
// other shove is allowed and plays none, and the tune waits for the crate to
// come back (#1770). The room opens when the crate reaches the socket with
// the whole tune played. Reaching it any other way buzzes and puts the crate
// back, and so does the budget: twice the route's shoves. The last
// PUSH_WARN shoves tick, and the crate blinks amber.
//
// No shove can trap the crate: room.c keeps it PUSH_SEAL_MIN/MAX tiles off
// the walls, so the hero always fits behind it, and the floor in between is
// cleared. quintra-procgen push_seal.rs searches every state a player can
// push it into and proves both that and the route from every hero position.
// Every entry prepares the room again, so leaving resets it.
#include <gb/gb.h>
#include <gb/cgb.h>
#include "audio/sfx.h"
#include "game/entity.h"
#include "game/player.h"
#include "game/puzzle.h"
#include "game/room.h"
#include "render/tiles.h"

static const u8 stone[4] = { BGT_BLOCK, BGT_BLOCK_TR, BGT_BLOCK_BL, BGT_BLOCK_BR };

static void paint(u8 x, u8 y, u8 tile, u8 attr) {
    room_tilemap[y][x] = tile;
    VBK_REG = 0;
    set_bkg_tiles(ROOM_BG_MAP_X(x), ROOM_BG_MAP_Y(y), 1, 1, &tile);
    VBK_REG = 1;
    set_bkg_tiles(ROOM_BG_MAP_X(x), ROOM_BG_MAP_Y(y), 1, 1, &attr);
    VBK_REG = 0;
}

static u8 distance(u8 a, u8 b) { return a > b ? a - b : b - a; }

static u8 route_length(const u8 *route) {
    return distance(route[0], room_socket_x) + distance(route[1], room_socket_y);
}

// The 2x2 at (x, y): the crate's stone, or one tile and colour.
static void quad(u8 x, u8 y, u8 tile, u8 attr) {
    u8 i;
    for (i = 0; i < 4; ++i)
        paint(x + (i & 1), y + (i >> 1), tile ? tile : stone[i], attr);
}

// Every eighth frame: retint the turn mark after a shove's redraw or a
// return from the Pack, and keep the crate in the turn mark's crystal colour
// (#2066: room cover crates and hidden cairns share its stone, and none of
// them gates the Colossus; this one does). Once a reset is near it blinks
// amber instead.
void push_seal_hint(const u8 *route, u8 bx, u8 by) BANKED {
    u8 i, x, y, attr;
    u8 low = (u8)(PUSH_SEAL_SHOVES + PUSH_WARN) >= (u8)(route_length(route) << 1);
    VBK_REG = 1;
    for (i = 0; i < 4; ++i) {
        x = route[2] + (i & 1);
        y = route[3] + (i >> 1);
        if (room_tilemap[y][x] == BGT_FLOOR3) {
            attr = BGPAL_CRYSTAL;
            set_bkg_tiles(ROOM_BG_MAP_X(x), ROOM_BG_MAP_Y(y), 1, 1, &attr);
        }
        attr = (low && (entity_anim_counter & 8)) ? BGPAL_CRACK : BGPAL_CRYSTAL;
        x = bx + (i & 1);
        y = by + (i >> 1);
        set_bkg_tiles(ROOM_BG_MAP_X(x), ROOM_BG_MAP_Y(y), 1, 1, &attr);
    }
    VBK_REG = 0;
}

// The floor is clear three tiles round the start on all sides. Move anyone
// in its footprint clear before the stone rematerializes.
static void clear_start(u8 x, u8 y) {
    i16 px = x * 8, py = y * 8;
    u8 i;
    if (player.x > px - 16 && player.x < px + 16 &&
        player.y > py - 16 && player.y < py + 16) {
        player.x = px;
        player.y = py + 16;
    }
    for (i = 0; i < MAX_ENTITIES; ++i) {
        entity_t *e = &entities[i];
        if ((e->flags & EF_ACTIVE) && e->type == ENT_ENEMY &&
            e->x > px - 16 && e->x < px + 16 &&
            e->y > py - 16 && e->y < py + 16) {
            e->x = px;
            e->y = py - 16;
        }
    }
}

// Is (cx, cy) the route's tile number n? Walk it from the start.
static u8 on_route(const u8 *route, u8 n, u8 cx, u8 cy) {
    u8 x = route[0], y = route[1], gx = route[2], gy = route[3];
    while (n--) {
        if (x == gx && y == gy) { gx = room_socket_x; gy = room_socket_y; }
        if (x < gx) ++x;
        else if (x > gx) --x;
        else if (y < gy) ++y;
        else --y;
    }
    return x == cx && y == cy;
}

u8 push_seal_step(u8 *route, u8 *bx, u8 *by) BANKED {
    static const u8 tune[9] = { 0, 1, 2, 0, 1, 2, 4, 3, 4 };
    u8 x = *bx, y = *by, i, seated;
    u8 length = route_length(route), left;
    if (room_tilemap[y][x + 1] == BGT_BLOCK) ++x;
    else if (room_tilemap[y][x - 1] == BGT_BLOCK) --x;
    else if (room_tilemap[y + 1][x] == BGT_BLOCK) ++y;
    else if (room_tilemap[y - 1][x] == BGT_BLOCK) --y;
    *bx = x;
    *by = y;
    ++PUSH_SEAL_SHOVES;
    if (on_route(route, (u8)(route[4] + 1), x, y)) {
        if (++route[4] == length) {
            sfx_play_rune_final(3);
            quad(x, y, 0, BGPAL_WALL);   // seated: plain stone again
            return 1;
        }
        sfx_play_rune(tune[(u8)(route[4] - 1)]);
        i = 1;
    } else i = 0;
    seated = (x == room_socket_x && y == room_socket_y);
    left = (u8)((length << 1) - PUSH_SEAL_SHOVES);
    if (seated || !left) {
        // The wrong tune on the gold, or the budget is spent.
        if (seated) sfx_play_buzz();
        else sfx_play_tone_miss();
        room_shake(1, 14);
        clear_start(route[0], route[1]);
        quad(x, y, BGT_FLOOR, BGPAL_FLOOR);
        quad(route[0], route[1], 0, BGPAL_CRYSTAL);
        *bx = route[0];
        *by = route[1];
        route[4] = 0;
        PUSH_SEAL_SHOVES = 0;
    } else {
        // room.c drew the moved crate as plain stone: tint it at once.
        quad(x, y, 0, BGPAL_CRYSTAL);
        if (left <= PUSH_WARN && !i) sfx_play(SFX_TICK);
    }
    // room.c left plain floor behind the crate: lay the marks again.
    for (i = 0; i < 4; ++i) {
        x = route[2] + (i & 1);
        y = route[3] + (i >> 1);
        if (room_tilemap[y][x] == BGT_FLOOR) paint(x, y, BGT_FLOOR3, BGPAL_CRYSTAL);
        x = room_socket_x + (i & 1);
        y = room_socket_y + (i >> 1);
        if (room_tilemap[y][x] == BGT_FLOOR) paint(x, y, BGT_FLOOR, BGPAL_DOOR);
    }
    return 0;
}

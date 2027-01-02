#pragma bank 55
// Push Seal (stages 1-2): a crate, a gold socket and the tune between them.
//
// #2065: the route is long and goes the wrong way first. A route is one of
// the shapes below, mirrored by two seed bits: 14 shoves in stage 1, 18 in
// stage 2. Its first shove heads away from the gold, it crosses its own
// path, and it ends 4 to 7 tiles from the start, off the start's row and
// column: the obvious way to the gold is wrong. Each shove's way is a note
// (down C, left E, right G, up B), so the tune spells the route, and the room
// plays it when the hero walks in, after every reset, and whenever the hero
// stands on the gold.
//
// #1770 stays: a shove onto the route's next tile plays the next note; any
// other shove is allowed and plays none, and the tune waits for the crate to
// come back. The room opens when the crate reaches the gold with the whole
// tune played. Reaching it any other way buzzes and puts the crate back, and
// so does the budget: twice the route's shoves. The last PUSH_WARN shoves
// tick, and the crate blinks amber.
//
// No shove can trap the crate: room.c keeps it PUSH_SEAL_MIN/MAX tiles off
// the walls, so the hero always fits behind it, and the floor in between is
// cleared. quintra-procgen push_seal.rs keeps a copy of the shapes (its test
// checks it against this file), searches every state a player can push the
// crate into and proves both that and every route from every hero position.
// Every entry prepares the room again, so leaving resets it.
#include <gb/gb.h>
#include <gb/cgb.h>
#include "audio/sfx.h"
#include "game/entity.h"
#include "game/player.h"
#include "game/puzzle.h"
#include "game/room.h"
#include "game/run_state.h"
#include "render/tiles.h"

// route[] (puzzle.c's rune_order, five bytes): the start's x and y, the
// shape (bits 0-3: shape and stage, bit 6: mirrored left-right, bit 7:
// mirrored top-bottom), the preview's clock, and the notes played.
#define R_SHAPE   2
#define R_PREVIEW 3
#define R_NOTES   4
#define PREVIEW_IDLE 0xFF
#define PREVIEW_REST 6     // hint ticks (8 frames each) before the first note
// Whether the hero stood on the gold at the last hint tick.
#define ON_GOLD (room_rune_pitch[1])

// Ways: 0 right, 1 left, 2 down, 3 up, two bits each, first shove lowest.
// Each shape's start (for the unmirrored route; a mirror reflects it) is the
// legal start nearest the room's middle whose mirrors are legal too.
// quintra-procgen push_seal.rs SHAPES copies this table (parsed by its test).
typedef struct { u8 len, x, y, ways[5]; } seal_shape_t;
static const seal_shape_t shapes[16] = {
    // PUSH_SEAL_SHAPES_BEGIN
    { 14, 9, 7, { 0xD5, 0x03, 0xAA, 0x02, 0x00 } },   // LLLUURRRDDDDDR
    { 14, 9, 7, { 0xA0, 0xF5, 0x7F, 0x09, 0x00 } },   // RRDDLLUUUUULLD
    { 14, 9, 7, { 0xF5, 0x83, 0x0A, 0x0F, 0x00 } },   // LLUUURRDDDRRUU
    { 14, 9, 7, { 0x2A, 0xFC, 0x55, 0x0F, 0x00 } },   // DDDRRUUULLLLUU
    { 14, 9, 7, { 0x80, 0x56, 0x7F, 0x05, 0x00 } },   // RRRDDLLLUUULLL
    { 14, 9, 7, { 0x0F, 0x5A, 0x55, 0x09, 0x00 } },   // UURRDDLLLLLLLD
    { 14, 9, 7, { 0x0A, 0x5F, 0x7D, 0x05, 0x00 } },   // DDRRUULLLUULLL
    { 14, 9, 7, { 0x5F, 0x0A, 0x80, 0x02, 0x00 } },   // UULLDDRRRRRDDR
    { 18, 9, 7, { 0x00, 0x6A, 0xD5, 0x5F, 0x0A } },   // RRRRDDDLLLLUUULLDD
    { 18, 9, 7, { 0x95, 0x02, 0x3F, 0xA8, 0x06 } },   // LLLDDRRRUUURRDDDDL
    { 18, 9, 7, { 0xC0, 0x5F, 0xA9, 0x55, 0x0F } },   // RRRUUULLLDDDLLLLUU
    { 18, 9, 9, { 0x3F, 0xF0, 0xA5, 0x0A, 0x0A } },   // UUURRRUULLDDDDRRDD
    { 18, 9, 8, { 0xF0, 0x5F, 0xAA, 0xF5, 0x0F } },   // RRUUUULLDDDDLLUUUU
    { 18, 9, 7, { 0xF5, 0x03, 0x6A, 0xA9, 0x00 } },   // LLUUURRRDDDLLDDDRR
    { 18, 9, 7, { 0x55, 0x0F, 0xA8, 0x00, 0x0F } },   // LLLLUURRRDDDRRRRUU
    { 18, 9, 7, { 0xAA, 0xF5, 0x0F, 0x7F, 0x09 } },   // DDDDLLUUUURRUUULLD
    // PUSH_SEAL_SHAPES_END
};
// A way's note: right G, left E, down C, up B (sfx_play_rune's degrees).
static const u8 way_note[4] = { 3, 2, 0, 4 };

static const u8 stone[4] = { BGT_BLOCK, BGT_BLOCK_TR, BGT_BLOCK_BL, BGT_BLOCK_BR };

static void paint(u8 x, u8 y, u8 tile, u8 attr) {
    room_tilemap[y][x] = tile;
    VBK_REG = 0;
    set_bkg_tiles(ROOM_BG_MAP_X(x), ROOM_BG_MAP_Y(y), 1, 1, &tile);
    VBK_REG = 1;
    set_bkg_tiles(ROOM_BG_MAP_X(x), ROOM_BG_MAP_Y(y), 1, 1, &attr);
    VBK_REG = 0;
}

static u8 route_length(const u8 *route) {
    return shapes[route[R_SHAPE] & 15].len;
}

// The way of shove number k (from 0), mirrored.
static u8 way(const u8 *route, u8 k) {
    u8 s = route[R_SHAPE];
    u8 w = (u8)((shapes[s & 15].ways[k >> 2] >> ((k & 3) << 1)) & 3);
    if (w < 2) { if (s & 0x40) w ^= 1; }
    else if (s & 0x80) w ^= 1;
    return w;
}

// The crate's tile after the first n shoves of the route.
static void route_tile(const u8 *route, u8 n, u8 *x, u8 *y) {
    u8 k, w, cx = route[0], cy = route[1];
    for (k = 0; k < n; ++k) {
        w = way(route, k);
        if (w == 0) ++cx;
        else if (w == 1) --cx;
        else if (w == 2) ++cy;
        else --cy;
    }
    *x = cx;
    *y = cy;
}

// The 2x2 at (x, y): the crate's stone, or one tile and colour.
static void quad(u8 x, u8 y, u8 tile, u8 attr) {
    u8 i;
    for (i = 0; i < 4; ++i)
        paint(x + (i & 1), y + (i >> 1), tile ? tile : stone[i], attr);
}

// Choose the route: its shape, start and gold (puzzle.c lays the room).
void push_seal_prepare(u8 s, u8 *route) BANKED {
    const seal_shape_t *sh;
    u8 x, y;
    // Stage 1 draws from the first eight shapes, stage 2 from the last.
    route[R_SHAPE] = (u8)((s & 7) | (run_state.bosses_beaten ? 8 : 0)
        | ((s & 8) ? 0x40 : 0) | ((s & 16) ? 0x80 : 0));
    sh = &shapes[route[R_SHAPE] & 15];
    x = sh->x;
    y = sh->y;
    if (route[R_SHAPE] & 0x40) x = (u8)(18 - x);
    if (route[R_SHAPE] & 0x80) y = (u8)(15 - y);
    route[0] = x;
    route[1] = y;
    route[R_PREVIEW] = 0;
    route[R_NOTES] = 0;
    PUSH_SEAL_SHOVES = 0;
    ON_GOLD = 0;
    route_tile(route, sh->len, &room_socket_x, &room_socket_y);
}

// Every eighth frame: keep the crate in the crystal colour (#2066: room
// cover crates and hidden cairns share its stone, and none of them gates the
// Colossus; this one does), blinking amber once a reset is near and flashing
// gold on each note of the room's own playing of the tune. Standing on the
// gold plays the tune again.
void push_seal_hint(u8 *route, u8 bx, u8 by) BANKED {
    u8 i, attr, note = 0;
    u8 len = route_length(route);
    u8 low = (u8)(PUSH_SEAL_SHOVES + PUSH_WARN) >= (u8)(len << 1);
    u8 on_gold = PUZZLE_SOCKET_AT((player.x + 8) >> 3, (player.y + 12) >> 3);
    if (on_gold && !ON_GOLD && route[R_PREVIEW] == PREVIEW_IDLE)
        route[R_PREVIEW] = PREVIEW_REST - 2;
    ON_GOLD = on_gold;
    if (route[R_PREVIEW] != PREVIEW_IDLE) {
        i = route[R_PREVIEW]++;
        if (i >= PREVIEW_REST && !((u8)(i - PREVIEW_REST) & 1)) {
            i = (u8)((u8)(i - PREVIEW_REST) >> 1);
            if (i < len) {
                sfx_play_rune(way_note[way(route, i)]);
                note = 1;
            } else route[R_PREVIEW] = PREVIEW_IDLE;
        }
    }
    attr = note ? BGPAL_DOOR
        : (low && (entity_anim_counter & 8)) ? BGPAL_CRACK : BGPAL_CRYSTAL;
    VBK_REG = 1;
    for (i = 0; i < 4; ++i)
        set_bkg_tiles(ROOM_BG_MAP_X(bx + (i & 1)), ROOM_BG_MAP_Y(by + (i >> 1)),
            1, 1, &attr);
    VBK_REG = 0;
}

// The floor is clear three tiles round the start on all sides. Move anyone
// in its footprint clear before the stone rematerializes.
// Within 15 pixels either way: c - 16 < v < c + 16.
static u8 near(i16 v, i16 c) {
    return (u16)(v - c + 15) < 31;
}

static void clear_start(u8 x, u8 y) {
    i16 px = x * 8, py = y * 8;
    u8 i;
    entity_t *e = entities;
    if (near(player.x, px) && near(player.y, py)) {
        player.x = px;
        player.y = py + 16;
    }
    for (i = 0; i < MAX_ENTITIES; ++i, ++e) {
        if ((e->flags & EF_ACTIVE) && e->type == ENT_ENEMY
            && near(e->x, px) && near(e->y, py)) {
            e->x = px;
            e->y = py - 16;
        }
    }
}

u8 push_seal_step(u8 *route, u8 *bx, u8 *by) BANKED {
    u8 x = *bx, y = *by, i, seated, nx, ny;
    u8 length = route_length(route), left;
    if (room_tilemap[y][x + 1] == BGT_BLOCK) ++x;
    else if (room_tilemap[y][x - 1] == BGT_BLOCK) --x;
    else if (room_tilemap[y + 1][x] == BGT_BLOCK) ++y;
    else if (room_tilemap[y - 1][x] == BGT_BLOCK) --y;
    *bx = x;
    *by = y;
    ++PUSH_SEAL_SHOVES;
    route[R_PREVIEW] = PREVIEW_IDLE;     // the hero's own notes take over
    route_tile(route, (u8)(route[R_NOTES] + 1), &nx, &ny);
    if (x == nx && y == ny) {
        i = way_note[way(route, route[R_NOTES])];
        if (++route[R_NOTES] == length) {
            sfx_play_rune_final(i);
            quad(x, y, 0, BGPAL_WALL);   // seated: plain stone again
            return 1;
        }
        sfx_play_rune(i);
        i = 1;
    } else i = 0;
    seated = (x == room_socket_x && y == room_socket_y);
    left = (u8)((length << 1) - PUSH_SEAL_SHOVES);
    if (seated || !left) {
        // The wrong tune on the gold, or the budget is spent: back to the
        // start, and the room plays the tune again.
        if (seated) sfx_play_buzz();
        else sfx_play_tone_miss();
        room_shake(1, 14);
        clear_start(route[0], route[1]);
        quad(x, y, BGT_FLOOR, BGPAL_FLOOR);
        quad(route[0], route[1], 0, BGPAL_CRYSTAL);
        *bx = route[0];
        *by = route[1];
        route[R_NOTES] = 0;
        route[R_PREVIEW] = 0;
        PUSH_SEAL_SHOVES = 0;
    } else {
        // room.c drew the moved crate as plain stone: tint it at once.
        quad(x, y, 0, BGPAL_CRYSTAL);
        if (left <= PUSH_WARN && !i) sfx_play(SFX_TICK);
    }
    // room.c left plain floor behind the crate: lay the gold again.
    for (i = 0; i < 4; ++i) {
        x = room_socket_x + (i & 1);
        y = room_socket_y + (i >> 1);
        if (room_tilemap[y][x] == BGT_FLOOR) paint(x, y, BGT_FLOOR, BGPAL_DOOR);
    }
    return 0;
}

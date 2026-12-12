#pragma bank 40
// The Tone Path (#1013). See tone_room.h for the room's contract. One file:
// layout, painter, entry, reset, the pocket's own crate shove and the
// per-frame rules. Bank 40, its own (banks 1-31 are full, 38-39 hold the
// other pockets).

#include <gb/gb.h>

#include "audio/sfx.h"
#include "core/types.h"
#include "game/dungeon_director.h"
#include "game/entity.h"
#include "game/player.h"
#include "game/procgen.h"
#include "game/rime_room.h"
#include "game/room.h"
#include "game/run_state.h"
#include "game/tone_room.h"
#include "render/hud.h"
#include "render/tiles.h"

extern u8 new_monsters_in_room;

#define tone_push_dir    (TONE_S->push_dir)
#define tone_push_t      (TONE_S->push_t)
#define tone_on_plate    (TONE_S->on_plate)
#define tone_near        (TONE_S->near)
#define tone_teaser_cd   (TONE_S->teaser_cd)
#define tone_teaser_step (TONE_S->teaser_step)
#define tone_teaser_t    (TONE_S->teaser_t)
#define tone_flash_t     (TONE_S->flash_t)
#define tone_flash_x     (TONE_S->flash_x)
#define tone_flash_y     (TONE_S->flash_y)
#define tone_lecture     (TONE_S->lecture)
#define tone_inside      (TONE_S->inside)

#define WX(lx) TONE_WX(lx)
#define WY(ly) TONE_WY(ly)
#define PX(lx) ((u8)(WX(lx) << 3))
#define PY(ly) ((u8)(WY(ly) << 3))

#define T_N 0
#define T_E 1
#define T_S 2
#define T_W 3
#define TEASER_GAP      24      // frames per teaser note (echo envelope)
#define TEASER_COOLDOWN 150
#define HINT_FLASH      20
#define LECTURE_FLASH   12
#define PUSH_HOLD       10      // frames of contact before a shove (room.c)

// TONE-LAYOUT-BEGIN (mirrored by scripts/test_tone_room.py)
// '#' wall  '.' floor  'g' vault gate  'G' vault plate  'R' reset plate
// The crate and the gold socket are state, painted over court floor.
static const char tone_layout[TONE_H][TONE_W + 1] = {
    "##############",
    "#............#",   // the court
    "#............#",
    "#............#",
    "#............#",
    "#............#",
    "#............#",   // gold socket (4..5, 6..7)
    "#............#",
    "#............#",
    "#............#",
    "#............#",
    "#............#",
    "##..##########",   // court gap (2..3)
    "........g....#",   // entrance rows 13..14 | vault gate (8, 13..14)
    "........g.GG.#",   // vault plate (10..11, 14..15)
    "#RR.....#.GG.#",   // reset plate (1..2, 15..16)
    "#RR.....#....#",
    "##############",
};
// TONE-LAYOUT-END

// TONE-BANK-BEGIN (mirrored by scripts/test_tone_room.py)
// Six shoves (N E S W), each a pitch: N E5, E G5, S D5, W C5. Every phrase
// ends West onto the socket, has a jog, never revisits an origin, and
// keeps every origin within x 0..3, y -2..2 of the socket.
static const char tone_bank[TONE_BANK][TONE_LEN + 1] = {
    "WNENWW",   // C E G E C C
    "WSESWW",   // C D G D C C
    "NEENWW",   // E G G E C C
    "SEESWW",   // D G G D C C
    "ENWWSW",   // G E C C D C
    "SWNWSW",   // D C E C D C
    "WWNENW",   // C C E G E C
    "ESWWNW",   // G D C C E C
};
// TONE-BANK-END

static const i8 tone_dx[4] = { 0, 1, 0, -1 };
static const i8 tone_dy[4] = { -1, 0, 1, 0 };
static const u8 tone_pitch[4] = { 2, 3, 1, 0 };   // rune steps: E5 G5 D5 C5

u8 tone_step_dir(u8 phrase, u8 step) BANKED {
    char c = tone_bank[phrase & (TONE_BANK - 1)][step];
    return c == 'N' ? T_N : c == 'E' ? T_E : c == 'S' ? T_S : T_W;
}

static void wset(u8 x, u8 y, u8 t) {
    if (y < ROOM_H) {
        if (x < ROOM_W) room_tilemap[y][x] = t;
        else room_world_extension[y][(u8)(x - ROOM_W)] = t;
    } else room_world_bottom[(u8)(y - ROOM_H)][x] = t;
}

static u8 want(u8 lx, u8 ly) {
    u8 dx = (u8)(lx - tone_cx), dy = (u8)(ly - tone_cy);
    switch (tone_layout[ly][lx]) {
        case '.':
            if (dx < 2 && dy < 2)
                return dy ? (dx ? BGT_BLOCK_BR : BGT_BLOCK_BL)
                          : (dx ? BGT_BLOCK_TR : BGT_BLOCK);
            return BGT_FLOOR;
        case 'g': return (tone_progress == TONE_LEN) ? BGT_FLOOR : BGT_DOOR_LOCKED;
        case 'G': return tone_paid ? BGT_SWITCH_PRESSED : BGT_SWITCH;
        case 'R': return BGT_SWITCH;
    }
    return BGT_WALL;
}

// Same attributes the room renderer gives these tiles (room.c and the
// TONE_SOCKET_ATTR override), so a live repaint and a BG reload agree.
static u8 attr_of(u8 t, u8 x, u8 y) {
    u8 a = TONE_SOCKET_ATTR(x, y, t);
    if (a != 0xFF) return a;
    if (t == BGT_DOOR_LOCKED) return BGPAL_CRACK;
    if (t == BGT_SWITCH || t == BGT_SWITCH_PRESSED) return BGPAL_DOOR;
    if (t == BGT_WALL || t == BGT_BLOCK || t == BGT_BLOCK_TR
        || t == BGT_BLOCK_BL || t == BGT_BLOCK_BR) return BGPAL_WALL;
    return BGPAL_FLOOR;
}

static void put_cell(u8 x, u8 y, u8 t, u8 a) {
    VBK_REG = 0;
    set_bkg_tiles(ROOM_BG_MAP_X(x), ROOM_BG_MAP_Y(y), 1, 1, &t);
    VBK_REG = 1;
    set_bkg_tiles(ROOM_BG_MAP_X(x), ROOM_BG_MAP_Y(y), 1, 1, &a);
    VBK_REG = 0;
}

// World arrays first, all at once, so collision and the rules see the new
// state this frame. Then VRAM: one vblank per row that changed (live).
static void paint(u8 live) {
    u8 x, y, t[TONE_W], a[TONE_W];
    u32 rows = 0;
    for (y = 0; y < TONE_H; ++y)
        for (x = 0; x < TONE_W; ++x) {
            u8 w = want(x, y);
            if (room_tile_at_px((i16)(WX(x) << 3), (i16)(WY(y) << 3)) == w)
                continue;
            wset(WX(x), WY(y), w);
            rows |= (u32)1 << y;
        }
    if (!live) return;
    for (y = 0; y < TONE_H; ++y) {
        if (!(rows & ((u32)1 << y))) continue;
        for (x = 0; x < TONE_W; ++x) {
            t[x] = want(x, y);
            a[x] = attr_of(t[x], WX(x), WY(y));
        }
        wait_vbl_done();
        VBK_REG = 0;
        set_bkg_tiles(ROOM_BG_MAP_X(WX(0)), ROOM_BG_MAP_Y(WY(y)), TONE_W, 1, t);
        VBK_REG = 1;
        set_bkg_tiles(ROOM_BG_MAP_X(WX(0)), ROOM_BG_MAP_Y(WY(y)), TONE_W, 1, a);
        VBK_REG = 0;
    }
}

// ---- hint flashes: VRAM only, so collision never changes ----

static void flash_clear(void) {
    u8 i, j, x, y, t;
    if (!tone_flash_t) return;
    tone_flash_t = 0;
    wait_vbl_done();
    for (j = 0; j < 2; ++j)
        for (i = 0; i < 2; ++i) {
            x = WX(tone_flash_x + i);
            y = WY(tone_flash_y + j);
            t = room_tile_at_px((i16)(x << 3), (i16)(y << 3));
            put_cell(x, y, t, attr_of(t, x, y));
        }
}

// Light the 2x2 at local origin (lx, ly) near-white (the crystal floor),
// skipping cells the crate covers.
static void flash_at(u8 lx, u8 ly, u8 frames) {
    u8 i, j, x, y;
    flash_clear();
    tone_flash_x = lx;
    tone_flash_y = ly;
    tone_flash_t = frames;
    tone_flashes++;
    wait_vbl_done();
    for (j = 0; j < 2; ++j)
        for (i = 0; i < 2; ++i) {
            x = WX(lx + i);
            y = WY(ly + j);
            if (room_tile_at_px((i16)(x << 3), (i16)(y << 3)) == BGT_FLOOR)
                put_cell(x, y, BGT_FLOOR2, BGPAL_CRYSTAL);
        }
}

// Origin of the crate after `steps` correct shoves from the start.
static void origin_after(u8 steps, u8 *ox, u8 *oy) {
    u8 i, d, x = tone_sx, y = tone_sy;
    for (i = 0; i < steps; ++i) {
        d = tone_step_dir(tone_phrase, i);
        x = (u8)(x + tone_dx[d]);
        y = (u8)(y + tone_dy[d]);
    }
    *ox = x;
    *oy = y;
}

static void flash_step(u8 steps, u8 frames) {
    u8 x, y;
    origin_after(steps, &x, &y);
    flash_at(x, y, frames);
}

static void hints_tick(void) {
    if (!tone_flash_t || --tone_flash_t) return;
    tone_flash_t = 1;
    flash_clear();
    // The shimmer walks the rest of the route once, then stops.
    if (tone_lecture && tone_lecture <= TONE_LEN) {
        flash_step(tone_lecture, LECTURE_FLASH);
        tone_lecture++;
    } else tone_lecture = 0;
}

// ---- the teaser: the socket sings the phrase ----

static void teaser_start(u8 delay) {
    tone_teaser_step = 0;
    tone_teaser_t = delay;
    tone_teaser_cd = TEASER_COOLDOWN;
    tone_teasers++;
}

static void teaser_tick(void) {
    if (tone_teaser_cd) tone_teaser_cd--;
    if (tone_teaser_step == 0xFF || --tone_teaser_t) return;
    if (tone_teaser_step >= TONE_LEN) { tone_teaser_step = 0xFF; return; }
    sfx_play_rune_echo(tone_pitch[tone_step_dir(tone_phrase, tone_teaser_step)]);
    tone_teaser_step++;
    tone_teaser_t = TEASER_GAP;
}

u8 tone_chime(void) BANKED {
    if (rime_live != 7 || tone_progress == TONE_LEN) return 0;
    // After Echo Chime's own fanfare, so the first note is not cut.
    teaser_start(40);
    return 1;
}

// ---- entry state ----

static void restore(void) {
    tone_cx = tone_sx;
    tone_cy = tone_sy;
    tone_progress = 0;
    tone_misses = 0;
    tone_push_dir = 0xFF;
    tone_push_t = 0;
    tone_lecture = 0;
    tone_teaser_step = 0xFF;
    tone_teaser_t = 0;
    tone_near = 0;              // the next approach sings
    rime_charge = 0;
    room_freeze_beats = 0;
}

// Pick the phrase and place the crate at the socket minus its route.
static void choose(void) {
    u8 i, d;
    tone_phrase = (u8)((u8)run_state.run_seed ^ (u8)(run_state.run_seed >> 8)
        ^ rime_cell) & (TONE_BANK - 1);
    tone_sx = TONE_SOCKET_X;
    tone_sy = TONE_SOCKET_Y;
    for (i = 0; i < TONE_LEN; ++i) {
        d = tone_step_dir(tone_phrase, i);
        tone_sx = (u8)(tone_sx - tone_dx[d]);
        tone_sy = (u8)(tone_sy - tone_dy[d]);
    }
}

// The pocket owns every hostile in this room: procgen's pack and its shots
// are cleared on entry, as in the Turret Churn.
static void sweep(void) {
    u8 i;
    for (i = 0; i < MAX_ENTITIES; ++i) {
        entity_t *e = &entities[i];
        if (!(e->flags & EF_ACTIVE)) continue;
        if (e->type == ENT_ENEMY
            || (e->type == ENT_PROJECTILE && !(e->flags & EF_PLAYER_PROJ))) {
            entity_kill(i);
            continue;
        }
        if (e->type == ENT_PICKUP
            && e->x + 8 >= (i16)((TONE_X0 - 4) * 8)
            && e->y + 8 >= (i16)(TONE_Y0 * 8)) {
            e->x = 72;
            e->y = (i16)(PY(TONE_ENTRY_Y) - (i16)(i << 1));
        }
    }
}

u8 tone_prepare(void) BANKED {
    u8 x, y;
    if (!procgen_current_room_is_large || room_world_width < ROOM_WIDE_W_PX
        || room_world_height < ROOM_WIDE_H_PX) return 0;
    sweep();
    room_encounter_kind = ENCOUNTER_SKIRMISH;
    room_return_echo_kind = 0;
    choose();
    restore();
    tone_paid = 0;
    tone_teasers = 0;
    tone_flashes = 0;
    tone_flash_t = 0;
    tone_teaser_cd = 0;
    tone_on_plate = 0;
    tone_inside = 0;
    paint(0);
    // An always-open apron west of the entrance, then a two-tile corridor
    // on the entrance rows back to the central trail (x 9..10).
    for (y = (u8)(TONE_ENTRY_Y - 1); y <= (u8)(TONE_ENTRY_Y + 2); ++y)
        for (x = (u8)(TONE_X0 - 4); x < TONE_X0; ++x)
            wset(x, WY(y), BGT_FLOOR);
    for (y = TONE_ENTRY_Y; y <= (u8)(TONE_ENTRY_Y + 1); ++y)
        for (x = 11; x < (u8)(TONE_X0 - 4); ++x)
            wset(x, WY(y), BGT_FLOOR);
    rime_jagger_hold = 0;
    rime_resets = 0;
    rime_live = 7;
    new_monsters_in_room = 1;
    return 1;
}

static void restore_live(void) {
    flash_clear();
    restore();
    paint(1);
}

void tone_reset(void) BANKED {
    restore_live();
    // Puzzle state only: HP, MP and the vault's payout are untouched.
    player.x = (i16)PX(4);
    player.y = (i16)(PY(TONE_ENTRY_Y) - 4);
    if (player.iframes < 45) player.iframes = 45;
    rime_resets++;
    tone_on_plate = 1;
    sfx_play(SFX_PORTAL);
    room_shake(1, 10);
}

// ---- the shove ----

static u8 is_crate_px(i16 px, i16 py) {
    u8 lx, ly;
    if (px < 0 || py < 0) return 0;
    lx = (u8)((u8)(px >> 3) - TONE_X0);
    ly = (u8)((u8)(py >> 3) - TONE_Y0);
    return ((u8)(lx - tone_cx) < 2 && (u8)(ly - tone_cy) < 2) ? 1 : 0;
}

// The d-pad direction pressing into the crate, room.c's leading-edge
// probes (1 px past the collision box, both cross-axis corners). 0xFF none.
static u8 contact(void) {
    u8 k = joypad() & (J_UP | J_DOWN | J_LEFT | J_RIGHT);
    i16 x = player.x, y = player.y;
    if (k == J_LEFT)
        return (is_crate_px(x + 1, y + 9) || is_crate_px(x + 1, y + 14)) ? T_W : 0xFF;
    if (k == J_RIGHT)
        return (is_crate_px(x + 14, y + 9) || is_crate_px(x + 14, y + 14)) ? T_E : 0xFF;
    if (k == J_UP)
        return (is_crate_px(x + 3, y - 1) || is_crate_px(x + 12, y - 1)) ? T_N : 0xFF;
    if (k == J_DOWN)
        return (is_crate_px(x + 3, y + 16) || is_crate_px(x + 12, y + 16)) ? T_S : 0xFF;
    return 0xFF;
}

// Both cells the crate's leading edge would move into are open floor.
static u8 room_ahead(u8 d) {
    u8 nx = (u8)(tone_cx + tone_dx[d]), ny = (u8)(tone_cy + tone_dy[d]);
    u8 i, j;
    for (j = 0; j < 2; ++j)
        for (i = 0; i < 2; ++i) {
            u8 lx = (u8)(nx + i), ly = (u8)(ny + j);
            if ((u8)(lx - tone_cx) < 2 && (u8)(ly - tone_cy) < 2) continue;
            if (lx >= TONE_W || ly >= TONE_H || tone_layout[ly][lx] != '.')
                return 0;
        }
    return 1;
}

// A crate never lands on the hero: step them off the 2x2 at (lx, ly).
static void eject_hero(u8 lx, u8 ly) {
    i16 hx = (i16)player.x + 5, hy = (i16)player.y + 9;
    i16 bx = (i16)PX(lx), by = (i16)PY(ly);
    if (hx + 6 <= bx || hx >= bx + 16 || hy + 6 <= by || hy >= by + 16) return;
    player.y = (i16)(by + 16 - 9 + 1);  // just south: court floor (margin 2)
    if (player.iframes < 30) player.iframes = 30;
}

static void solve(void) {
    flash_clear();
    tone_lecture = 0;
    tone_teaser_step = 0xFF;
    paint(1);
    sfx_play_rune_final(tone_pitch[T_W]);
    room_shake(1, 18);
}

static void miss(void) {
    if (tone_misses < 8) tone_misses++;
    tone_progress = 0;
    tone_teaser_step = 0xFF;
    sfx_play_tone_miss();
    tone_cx = tone_sx;
    tone_cy = tone_sy;
    eject_hero(tone_cx, tone_cy);
    paint(1);
    if (tone_misses == 6) {
        tone_lecture = 2;
        flash_step(1, LECTURE_FLASH);
    } else if (tone_misses >= 3) {
        tone_lecture = 0;
        flash_step(1, HINT_FLASH);
    }
}

static void shove(u8 d) {
    if (tone_step_dir(tone_phrase, tone_progress) != d) { miss(); return; }
    tone_cx = (u8)(tone_cx + tone_dx[d]);
    tone_cy = (u8)(tone_cy + tone_dy[d]);
    tone_progress++;
    flash_clear();
    tone_lecture = 0;
    tone_teaser_step = 0xFF;
    if (tone_progress == TONE_LEN) { solve(); return; }
    paint(1);
    sfx_play_rune(tone_pitch[d]);
    // Past three misses, each correct shove lights the next cell too.
    if (tone_misses >= 3) flash_step(tone_progress + 1, HINT_FLASH);
}

static void push_step(void) {
    u8 d;
    if (tone_progress == TONE_LEN) return;
    d = contact();
    if (d == 0xFF || !room_ahead(d)) {
        // A brushed d-pad decays the hold instead of restarting it.
        if (tone_push_t > 2) tone_push_t -= 2;
        else { tone_push_t = 0; tone_push_dir = 0xFF; }
        return;
    }
    if (d != tone_push_dir) { tone_push_dir = d; tone_push_t = 0; }
    if (++tone_push_t < PUSH_HOLD) return;
    tone_push_t = 0;
    tone_push_dir = 0xFF;
    shove(d);
}

static void pay(void) {
    tone_paid = 1;
    player.hp = player.hp_max;
    player.mp = player.mp_max;
    hud_redraw_hp();
    hud_redraw_mp();
    paint(1);
    sfx_play(SFX_PUZZLE);
}

void tone_tick(void) BANKED {
    u8 lx, ly, inside, on_plate, near;
    new_monsters_in_room = 1;
    if (room_freeze_beats) room_freeze_beats = 0;

    lx = (u8)((u8)((player.x + 8) >> 3) - TONE_X0);
    ly = (u8)((u8)((player.y + 12) >> 3) - TONE_Y0);
    inside = (lx < TONE_W && ly < TONE_H) ? 1 : 0;

    // Walking out restores the entry state (the vault's payout stays).
    if (tone_inside && !inside
        && (tone_progress || tone_misses || tone_cx != tone_sx || tone_cy != tone_sy))
        restore_live();
    tone_inside = inside;

    // The reset plate answers the step onto it, never standing still.
    on_plate = (inside && (u8)(lx - TONE_PLATE_X) < 2
        && (u8)(ly - TONE_PLATE_Y) < 2) ? 1 : 0;
    if (on_plate && !tone_on_plate) {
        tone_reset();
        return;
    }
    tone_on_plate = on_plate;

    teaser_tick();
    hints_tick();
    if (!inside) return;

    // The socket sings when the hero first comes within two tiles of it.
    near = ((u8)(lx - (TONE_SOCKET_X - 2)) < 6
        && (u8)(ly - (TONE_SOCKET_Y - 2)) < 6) ? 1 : 0;
    if (near && !tone_near && !tone_teaser_cd && tone_teaser_step == 0xFF
        && tone_progress < TONE_LEN && !tone_push_t)
        teaser_start(1);
    tone_near = near;

    push_step();

    if (!tone_paid && tone_progress == TONE_LEN
        && (u8)(lx - TONE_GOAL_X) < 2 && (u8)(ly - TONE_GOAL_Y) < 2) pay();
}

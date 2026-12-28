#pragma bank 68   /* pinned: banks 1-63 are full or nearly so (#1899) */
// Duskharrow's black holes (#1907). See dusk_voids.h.
#include <gb/gb.h>
#include <gb/cgb.h>

#include "audio/floor_sfx.h"
#include "audio/sfx.h"
#include "core/rng.h"
#include "core/types.h"
#include "game/boss_doom.h"
#include "game/boss_floor.h"
#include "game/boss_phase.h"
#include "game/dusk_voids.h"
#include "game/fight_relief.h"
#include "game/player.h"
#include "game/room.h"
#include "game/run_state.h"
#include "render/palette.h"
#include "render/tiles.h"
#include "game/dusk_voids_tiles_gen.h"

#define EASY RUN_IS_EASY()
#define LINK_WARNING 96          // boss_phase_clock as the link is announced
#define TURN_TICKS   15          // ticks a frame of the vortex shows (mask)

static const u8 col_x[4] = { 4, 10, 15, 21 };
static const u8 row_y[3] = { 2, 7, 12 };
// Open at once, by act (#1907). Average pilot, wins of 160: none 71, 2 / 3 / 3
// 38, 2 / 2 / 2 46, 1 / 2 / 2 52; the goal is one in three. The holes hardly ever
// bite: the room they take is the room his bullets need.
static const u8 cap[4] = { 0, 1, 2, 2 };

// Colour 0 is the live floor's own shade, so the rim sits on the floor at
// Nightfall and under a Will wash too.
#define CORE  BGR555(1, 0, 3)
#define CLOUD BGR555(13, 3, 20)
#define RIM   BGR555(30, 13, 31)

u8 dv_spot[DV_SLOTS], dv_look[DV_SLOTS], dv_rows[DV_SLOTS], dv_warn[DV_SLOTS];
static u16 dv_left[DV_SLOTS];    // ticks an open hole still has
static u8 dv_armed;              // this link has not dropped its pair yet
static u8 dv_clock;              // the vortex's turning
static u8 dv_aimed;              // the next single drop is the one near the hero
static u8 dv_violet;             // the door slot wears the vortex's colours
static u16 dv_doors[4];          // and these are the doors' own

// ------------------------------------------------------------ drawing

static void colours_on(void) {
    u16 c[4];
    u8 k;
    c[0] = palette_bg_shadow[BGPAL_FLOOR][2];
    if (dv_violet && palette_bg_shadow[BGPAL_DOOR][3] == RIM
        && palette_bg_shadow[BGPAL_DOOR][0] == c[0]) return;
    if (!dv_violet)
        for (k = 0; k < 4; ++k) dv_doors[k] = palette_bg_shadow[BGPAL_DOOR][k];
    c[1] = CORE; c[2] = CLOUD; c[3] = RIM;
    boss_pal_step(BGPAL_DOOR, c);
    dv_violet = 1;
}

static void colours_off(void) {
    if (!dv_violet) return;
    dv_violet = 0;
    // A room draw may have put the doors' own colours back already.
    if (palette_bg_shadow[BGPAL_DOOR][3] != RIM) return;
    boss_pal_step(BGPAL_DOOR, dv_doors);
}

static void art(u8 first, u8 count) {
    VBK_REG = 1;
    set_bkg_data((u8)(DV_TILE + first), count,
                 void_tiles[(dv_clock >> 4) & 3] + ((u16)first << 4));
    VBK_REG = 0;
}

// One row of a slot's three, as its look.
static void row_draw(u8 i, u8 r) {
    u8 k, t[3], a[3];
    u8 look = dv_look[i], x = col_x[dv_spot[i] & 3];
    u8 y = (u8)(row_y[dv_spot[i] >> 2] + r), id = (u8)(DV_TILE + r + (r << 1));
    for (k = 0; k < 3; ++k) {
        if (look == DV_OPEN) {
            t[k] = (u8)(id + k);
            a[k] = 0x08 | BGPAL_DOOR;
            continue;
        }
        room_floor_cell((u8)(x + k), y, &t[k], &a[k]);
        if (look == DV_MARK) {           // the cracked look of every patch
            t[k] = BGT_FLOOR2;
            a[k] = (u8)((a[k] & 0xF0) | BGPAL_CRACK);
        }
    }
    x = ROOM_BG_MAP_X(x);
    y = ROOM_BG_MAP_Y(y);
    VBK_REG = 0; set_bkg_tiles(x, y, 3, 1, t);
    VBK_REG = 1; set_bkg_tiles(x, y, 3, 1, a);
    VBK_REG = 0;
}

static void look_set(u8 i, u8 look) {
    dv_look[i] = look;
    dv_rows[i] = 0;
}

// Draws at most n rows: a pair of holes is 18 cells, too much for one tick.
static void rows_step(u8 n) {
    u8 i;
    for (i = 0; i < DV_SLOTS; ++i) {
        while (dv_spot[i] != DV_NONE && dv_rows[i] < 3) {
            if (!n) return;
            row_draw(i, dv_rows[i]++);
            --n;
            if (dv_rows[i] == 3 && dv_look[i] == DV_CLOSING) dv_spot[i] = DV_NONE;
        }
    }
}

// ------------------------------------------------------------ the spots

static u8 spot_free(u8 s) {
    u8 i;
    // Nightfall's lanterns stand beside the four corner spots.
    if (boss_act >= 3 && ((s & 3) == 0 || (s & 3) == 3) && (s >> 2) != 1) return 0;
    for (i = 0; i < DV_SLOTS; ++i) if (dv_spot[i] == s) return 0;
    return 1;
}

static u8 gap(u8 a, u8 b) { return a > b ? (u8)(a - b) : (u8)(b - a); }

static u8 spot_nearest(void) {
    u8 s, best = DV_NONE, far = 255;
    u8 fx = (u8)(player.x + 8), fy = (u8)(player.y + 12);
    for (s = 0; s < DV_SPOTS; ++s) {
        u8 d;
        if (!spot_free(s)) continue;
        d = (u8)((gap(fx, (u8)((col_x[s & 3] << 3) + 12)) >> 1)
            + (gap(fy, (u8)((row_y[s >> 2] << 3) + 12)) >> 1));
        if (d < far) { far = d; best = s; }
    }
    return best;
}

// A free one on screen, from a random start.
static u8 spot_random(void) {
    u8 k, s = rng_next_u8() & 15;
    if (s >= DV_SPOTS) s = (u8)(s - DV_SPOTS);
    for (k = 0; k < DV_SPOTS; ++k) {
        u8 x = (u8)(col_x[s & 3] << 3);
        if (x >= room_camera_x && (u8)(x - room_camera_x) <= 136 && spot_free(s)) return s;
        s = (u8)(s + 5);                 // 5 and 12 share no factor: all visited
        if (s >= DV_SPOTS) s = (u8)(s - DV_SPOTS);
    }
    return DV_NONE;
}

static void mark(u8 s) {
    u8 i;
    if (s == DV_NONE) return;
    for (i = 0; i < DV_SLOTS; ++i) if (dv_spot[i] == DV_NONE) break;
    if (i == DV_SLOTS) return;
    dv_spot[i] = s;
    dv_warn[i] = EASY ? DV_WARN_EASY : DV_WARN;
    dv_left[i] = DV_LIVE;
    look_set(i, DV_MARK);
}

static u8 holes_now(void) {
    u8 i, n = 0;
    for (i = 0; i < DV_SLOTS; ++i)
        if (dv_spot[i] != DV_NONE && dv_look[i] != DV_CLOSING) ++n;
    return n;
}

// Room for one more: the hole with the least time left closes first. Returns
// how many are left (warning or open).
static u8 make_room(u8 most) {
    for (;;) {
        u8 i, n = 0, old = DV_NONE;
        for (i = 0; i < DV_SLOTS; ++i) {
            if (dv_spot[i] == DV_NONE || dv_look[i] == DV_CLOSING) continue;
            n++;
            if (old == DV_NONE || dv_left[i] < dv_left[old]) old = i;
        }
        if (n <= most) return n;
        look_set(old, DV_CLOSING);
    }
}

// ------------------------------------------------------------ the hero

static void bite(void) {
    u8 i, dx, dy, dmg;
    u8 fx = (u8)(player.x + 8), fy = (u8)(player.y + 12);
    if (player.iframes || player.shield_timer) return;
    for (i = 0; i < DV_SLOTS; ++i) {
        if (dv_look[i] != DV_OPEN || dv_rows[i] < 3 || dv_spot[i] == DV_NONE) continue;
        dx = gap(fx, (u8)((col_x[dv_spot[i] & 3] << 3) + 12));
        if (dx > 11) continue;
        dy = gap(fy, (u8)((row_y[dv_spot[i] >> 2] << 3) + 12));
        if (dy > 11 || (u8)(dx + dy) > 15) continue;      // round: no corners
        // A whole heart, as the boss's body costs (#1828): the stage's share
        // (fight_colossus_soak, 42% here) would make some touches free.
        dmg = EASY ? 1 : DV_DAMAGE;
        player.hp = player.hp > dmg ? (u8)(player.hp - dmg) : 0;
        player.iframes = DV_IFRAMES;
        fight_hurt_feedback(dmg, SFX_HURT);
        return;
    }
}

// ------------------------------------------------------------ the API

void voids_reset(void) BANKED {
    u8 i;
    for (i = 0; i < DV_SLOTS; ++i) {
        dv_spot[i] = DV_NONE;
        dv_look[i] = DV_CLOSING;
        dv_rows[i] = 3;
        dv_warn[i] = 0;
    }
    dv_armed = 0;
    dv_aimed = 1;
    dv_clock = 0;
    dv_violet = 0;
    boss_floor_throb = 0;
    art(0, 9);
}

void voids_close(void) BANKED {
    u8 i;
    for (i = 0; i < DV_SLOTS; ++i) {
        if (dv_spot[i] == DV_NONE || dv_look[i] == DV_CLOSING) continue;
        if (dv_look[i] == DV_MARK) sfx_floor_stop();
        look_set(i, DV_CLOSING);
    }
    boss_floor_throb = 0;
}

void voids_clear(void) BANKED {
    voids_close();
    rows_step(DV_SLOTS * 3);
    colours_off();
}

void voids_repaint(void) BANKED {
    u8 i;
    art(0, 9);
    for (i = 0; i < DV_SLOTS; ++i) {
        // The redraw already put a closing hole's floor back.
        if (dv_look[i] == DV_CLOSING) dv_spot[i] = DV_NONE;
        dv_rows[i] = 0;
    }
    rows_step(DV_SLOTS * 3);
    if (dv_violet) colours_on();
}

void voids_tick(u8 hunting) BANKED {
    u8 i, marks = 0, open = 0, opened = 0;
    // The link announces itself: the pair drops with it.
    if (boss_phase_clock < LINK_WARNING) dv_armed = 1;
    else if (dv_armed && hunting && boss_act) {
        dv_armed = 0;
        // Two while there is room for two. Then one, in place of the oldest,
        // near the hero and anywhere by turns, so each stays for two links. A
        // hole that is alone (Act II) stays until its time is up.
        i = EASY ? DV_CAP_EASY : cap[boss_act & 3];
        if (i > 1u || !holes_now()) {
            if (make_room((u8)(i - 1u)) + 2u <= i) {
                mark(spot_nearest());
                mark(spot_random());
                dv_aimed = 1;
            } else {
                mark(dv_aimed ? spot_nearest() : spot_random());
                dv_aimed ^= 1;
            }
            sfx_floor_wind();
        }
    }
    for (i = 0; i < DV_SLOTS; ++i) {
        if (dv_spot[i] == DV_NONE) continue;
        if (dv_look[i] == DV_MARK) {
            if (--dv_warn[i]) { marks = 1; continue; }
            look_set(i, DV_OPEN);
            opened = 1;
        }
        if (dv_look[i] == DV_OPEN) {
            open = 1;
            if (!--dv_left[i]) look_set(i, DV_CLOSING);
        }
    }
    boss_floor_throb = marks;
    if (opened) sfx_floor_strike();
    if (open) {
        colours_on();
        // Two tiles a tick: the next frame is whole in five.
        i = (u8)(++dv_clock & TURN_TICKS);
        if (i < 5) art((u8)(i << 1), i == 4 ? 1 : 2);
        bite();
    }
    rows_step(2);
    if (!open && dv_violet) {
        // Not before the last one's floor is back.
        for (i = 0; i < DV_SLOTS; ++i) if (dv_spot[i] != DV_NONE) return;
        colours_off();
    }
}

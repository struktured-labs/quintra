#pragma bank 76   /* pinned: banks 1-63 are full or nearly so (#1899) */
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
#include "game/status.h"
#include "render/palette.h"
#include "render/tiles.h"
#include "game/dusk_voids_tiles_gen.h"

#define EASY RUN_IS_EASY()
#define LINK_WARNING 96          // boss_phase_clock as the link is announced
#define TURN_TICKS   15          // ticks a frame of the vortex shows (mask)

static const u8 col_x[4] = { 4, 10, 15, 21 };
static const u8 row_y[3] = { 2, 7, 12 };
// Open at once, by act (#1967: Carmelo wants more than a pair). The holes hardly
// ever bite: the room they take is the room to dodge his bullets in, so his
// volleys slow while DV_MANY are open (duskharrow.c).
static const u8 cap[4] = { 0, 3, 4, 4 };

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
u8 dv_open;
static u8 dv_violet;             // the door slot wears the vortex's colours
static u16 dv_doors[4];          // and these are the doors' own
static u8 dv_acc;                // the pull's fifths of a pixel
u8 dv_spit;                      // ticks the hero still flies, and which way
static u8 dv_spit_way;           // 0 west, 1 east, 2 north, 3 south

static u8 gap(u8 a, u8 b) { return a > b ? (u8)(a - b) : (u8)(b - a); }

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

// Cell (x, y) lies in slot i's hole, or (arms) in a dust arm of it.
static u8 covers(u8 i, u8 x, u8 y, u8 arms) {
    u8 dx, dy;
    if (dv_spot[i] == DV_NONE || dv_look[i] == DV_CLOSING) return 0;
    dx = gap(x, (u8)(col_x[dv_spot[i] & 3] + 1));
    dy = gap(y, (u8)(row_y[dv_spot[i] >> 2] + 1));
    if (dx < 2 && dy < 2) return 1;
    return arms && dv_look[i] == DV_OPEN && ((!dx && dy < 4) || (!dy && dx < 4));
}

// The dust that streams in: row 3 is the arm above and the one below, row 4 the
// one on either side, two cells each. Never over another hole, a wall, or (going
// back to floor) another hole's arm.
static void arms_draw(u8 i, u8 r) {
    u8 k, j, x, y, t, a, far;
    for (k = 0; k < 4; ++k) {
        far = k & 1;                       // 0 beside the rim, 1 a tile out
        x = (u8)(col_x[dv_spot[i] & 3] + 1);
        y = (u8)(row_y[dv_spot[i] >> 2] + 1);
        j = (u8)(2u + far);
        if (r == 3) y = (k & 2) ? (u8)(y + j) : (u8)(y - j);
        else x = (k & 2) ? (u8)(x + j) : (u8)(x - j);
        if (!x || x > 26 || !y || y > 15) continue;
        for (j = 0; j < DV_SLOTS; ++j)
            if (j != i && covers(j, x, y, dv_look[i] != DV_OPEN)) break;
        if (j < DV_SLOTS) continue;
        if (dv_look[i] == DV_OPEN) {
            t = (u8)(DV_DUST + (r == 3 ? 2 : 0) + (far ^ 1));
            a = 0x08 | BGPAL_DOOR;
            if (k & 2) a |= r == 3 ? 0x40 : 0x20;
        } else room_floor_cell(x, y, &t, &a);
        x = ROOM_BG_MAP_X(x);
        y = ROOM_BG_MAP_Y(y);
        VBK_REG = 0; set_bkg_tiles(x, y, 1, 1, &t);
        VBK_REG = 1; set_bkg_tiles(x, y, 1, 1, &a);
        VBK_REG = 0;
    }
}

static void look_set(u8 i, u8 look) {
    dv_look[i] = look;
    dv_rows[i] = 0;
}

// Draws at most n rows: a pair of holes is 18 cells, too much for one tick.
static void rows_step(u8 n) {
    u8 i;
    for (i = 0; i < DV_SLOTS; ++i) {
        while (dv_spot[i] != DV_NONE && dv_rows[i] < DV_ROWS) {
            if (!n) return;
            if (dv_rows[i] < 3) row_draw(i, dv_rows[i]);
            else if (dv_look[i] != DV_MARK) arms_draw(i, dv_rows[i]);
            dv_rows[i]++;
            --n;
            if (dv_rows[i] == DV_ROWS && dv_look[i] == DV_CLOSING) dv_spot[i] = DV_NONE;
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

// Within a step of the spot: it would open under the hero's feet.
static u8 too_near(u8 s) {
    return gap((u8)(player.x + 8), (u8)((col_x[s & 3] << 3) + 12)) <= DV_STEP
        && gap((u8)(player.y + 12), (u8)((row_y[s >> 2] << 3) + 12)) <= DV_STEP;
}

static u8 spot_nearest(void) {
    u8 s, best = DV_NONE, far = 255;
    u8 fx = (u8)(player.x + 8), fy = (u8)(player.y + 12);
    for (s = 0; s < DV_SPOTS; ++s) {
        u8 d;
        if (!spot_free(s) || too_near(s)) continue;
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
        if (x >= room_camera_x && (u8)(x - room_camera_x) <= 136 && spot_free(s) && !too_near(s)) return s;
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

// Room for one more: the hole with the least time left closes first.
static void make_room(u8 most) {
    for (;;) {
        u8 i, n = 0, old = DV_NONE;
        for (i = 0; i < DV_SLOTS; ++i) {
            if (dv_spot[i] == DV_NONE || dv_look[i] == DV_CLOSING) continue;
            n++;
            if (old == DV_NONE || dv_left[i] < dv_left[old]) old = i;
        }
        if (n <= most) return;
        look_set(old, DV_CLOSING);
    }
}

// ------------------------------------------------------------ the hero

static const i8 way_x[4] = { -1, 1, 0, 0 }, way_y[4] = { 0, 0, -1, 1 };

// Out of slot i's hole, to the side with the most room before the next hole or
// wall: 40 px from the middle is where the flight ends.
static void spit_begin(u8 i) {
    u8 w, j, best = 0;
    u8 cx = (u8)((col_x[dv_spot[i] & 3] << 3) + 12), cy = (u8)((row_y[dv_spot[i] >> 2] << 3) + 12);
    dv_spit_way = 1;
    for (w = 0; w < 4; ++w) {
        i16 x = (i16)cx + way_x[w] * 40, y = (i16)cy + way_y[w] * 40;
        u8 room = 120;
        if (x < 16 || x > 208 || y < 20 || y > 124) continue;
        for (j = 0; j < DV_SLOTS; ++j) {
            u8 dx, dy;
            if (j == i || dv_spot[j] == DV_NONE || dv_look[j] == DV_CLOSING) continue;
            dx = gap((u8)x, (u8)((col_x[dv_spot[j] & 3] << 3) + 12));
            dy = gap((u8)y, (u8)((row_y[dv_spot[j] >> 2] << 3) + 12));
            if (dx < dy) dx = dy;
            if (dx < room) room = dx;
        }
        if (room > best) { best = room; dv_spit_way = w; }
    }
    dv_spit = DV_SPIT_TICKS;
}

static void spit(void) {
    u8 k;
    --dv_spit;
    for (k = 0; k < DV_SPIT_PX; ++k) {
        i16 nx = (i16)(player.x + way_x[dv_spit_way]), ny = (i16)(player.y + way_y[dv_spit_way]);
        if (!room_player_push_clear(nx, ny)) { dv_spit = 0; return; }
        player.x = (ppos_t)nx;
        player.y = (ppos_t)ny;
    }
}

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
        // Whole, as the boss's body costs (#1828): the stage's share
        // (fight_colossus_soak, 42% here) would make some touches free.
        dmg = EASY ? DV_DAMAGE_EASY : DV_DAMAGE;
        if (player.hp > dmg) player.hp = (u8)(player.hp - dmg);
        else player.hp = player.hp > 1u ? 1 : 0;     // the last half heart, once
        spit_begin(i);
        look_set(i, DV_CLOSING);
        player.iframes = DV_IFRAMES;
        fight_hurt_feedback(dmg, SFX_HURT);
        return;
    }
}

// The nearest open hole draws the hero in. Not in a dash, held still, or just
// after a hit: those i-frames are the way out.
static void pull(void) {
    u8 i, dx, dy, d, near = DV_PULL_R + 1u, at = 0, spd;
    u8 fx = (u8)(player.x + 8), fy = (u8)(player.y + 12), cx, cy;
    if (player.iframes || room_dash_timer || player_status_kind == QSTATUS_STOP) return;
    for (i = 0; i < DV_SLOTS; ++i) {
        if (dv_look[i] != DV_OPEN || dv_rows[i] < 3 || dv_spot[i] == DV_NONE) continue;
        dx = gap(fx, (u8)((col_x[dv_spot[i] & 3] << 3) + 12));
        dy = gap(fy, (u8)((row_y[dv_spot[i] >> 2] << 3) + 12));
        d = dx > dy ? dx : dy;
        if (d < near) { near = d; at = i; }
    }
    if (near > DV_PULL_R) { dv_acc = 0; return; }
    spd = STATUS_PLAYER_SPD_MODIFIED()
        ? status_player_effective_stat(QSTATUS_STAT_SPD) : player.spd;
    // Slow masks every other frame of the D-pad: half the walk, half the pull.
    if (player_status_kind == QSTATUS_SLOW) spd >>= 1;
    dv_acc = (u8)(dv_acc + spd);
    d = near <= DV_PULL_NEAR ? DV_PULL_NEAR_ACC : DV_PULL_FAR_ACC;
    cx = (u8)((col_x[dv_spot[at] & 3] << 3) + 12);
    cy = (u8)((row_y[dv_spot[at] >> 2] << 3) + 12);
    while (dv_acc >= d) {
        i16 nx = (i16)player.x, ny = (i16)player.y;
        dv_acc = (u8)(dv_acc - d);
        fx = (u8)(player.x + 8); fy = (u8)(player.y + 12);
        if (gap(fx, cx) > 1) nx += fx < cx ? 1 : -1;
        if (gap(fy, cy) > 1) ny += fy < cy ? 1 : -1;
        if (room_player_push_clear(nx, (i16)player.y)) player.x = (ppos_t)nx;
        if (room_player_push_clear((i16)player.x, ny)) player.y = (ppos_t)ny;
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
    dv_acc = 0;
    dv_spit = 0;
    dv_open = 0;
    dv_violet = 0;
    boss_floor_throb = 0;
    art(0, 13);
}

void voids_close(void) BANKED {
    u8 i;
    for (i = 0; i < DV_SLOTS; ++i) {
        if (dv_spot[i] == DV_NONE || dv_look[i] == DV_CLOSING) continue;
        if (dv_look[i] == DV_MARK) sfx_floor_stop();
        look_set(i, DV_CLOSING);
    }
    boss_floor_throb = 0;
    dv_open = 0;
}

void voids_clear(void) BANKED {
    voids_close();
    rows_step(DV_SLOTS * DV_ROWS);
    colours_off();
}

void voids_repaint(void) BANKED {
    u8 i;
    art(0, 13);
    for (i = 0; i < DV_SLOTS; ++i) {
        // The redraw already put a closing hole's floor back.
        if (dv_look[i] == DV_CLOSING) dv_spot[i] = DV_NONE;
        dv_rows[i] = 0;
    }
    rows_step(DV_SLOTS * DV_ROWS);
    if (dv_violet) colours_on();
}

void voids_tick(u8 hunting) BANKED {
    u8 i, marks = 0, open = 0, opened = 0;
    // The link announces itself: the pair drops with it.
    if (boss_phase_clock < LINK_WARNING) dv_armed = 1;
    else if (dv_armed && hunting && boss_act) {
        dv_armed = 0;
        // Two while there is room for two. Then one, in place of the oldest
        // once all are open, near the hero and anywhere by turns.
        i = EASY ? DV_CAP_EASY : cap[boss_act & 3];
        if (holes_now() + 2u <= i) {
            mark(spot_nearest());
            mark(spot_random());
            dv_aimed = 1;
        } else {
            make_room((u8)(i - 1u));
            mark(dv_aimed ? spot_nearest() : spot_random());
            dv_aimed ^= 1;
        }
        sfx_floor_wind();
    }
    for (i = 0; i < DV_SLOTS; ++i) {
        if (dv_spot[i] == DV_NONE) continue;
        if (dv_look[i] == DV_MARK) {
            // Not under the hero's feet: it waits, cracked, until they are off.
            if (dv_warn[i] > 1 || too_near(dv_spot[i])) {
                if (dv_warn[i] > 1) --dv_warn[i];
                marks = 1;
                continue;
            }
            look_set(i, DV_OPEN);
            opened = 1;
        }
        if (dv_look[i] == DV_OPEN) {
            ++open;
            if (!--dv_left[i]) look_set(i, DV_CLOSING);
        }
    }
    boss_floor_throb = marks;
    dv_open = open;
    if (opened) sfx_floor_strike();
    if (open) {
        colours_on();
        // Two tiles a tick: the next frame is whole in seven.
        i = (u8)(++dv_clock & TURN_TICKS);
        if (i < 7) art((u8)(i << 1), i == 6 ? 1 : 2);
        if (!dv_spit) pull();
        bite();
    }
    if (dv_spit) spit();
    rows_step(2);
    if (!open && dv_violet) {
        // Not before the last one's floor is back.
        for (i = 0; i < DV_SLOTS; ++i) if (dv_spot[i] != DV_NONE) return;
        colours_off();
    }
}

#pragma bank 73   /* beside unnamer_bar.c */
// The Unnamer's floor of night sky (#1910). See unnamer_sky.h.
//
// The sky's field is floor colour 2, the same as the plain floor tile's, so a
// plain cell and a sky cell beside it show no edge: the whole room darkens
// evenly through BG palette 0. That also lets the sky stand aside for what
// is drawn in the plain tile: while a Doom's omen runs the cells go back to
// it (its bars march in that tile's art), and nobody sees them change.
#include <gb/gb.h>
#include <gb/cgb.h>

#include "core/types.h"
#include "game/boss_doom.h"
#include "game/boss_floor.h"
#include "game/boss_phase.h"
#include "game/entity.h"
#include "game/player.h"
#include "game/procgen.h"
#include "game/room.h"
#include "game/run_state.h"
#include "game/spawn_reach.h"
#include "game/stage_pal.h"
#include "game/unnamer_bar.h"
#include "game/unnamer_sky.h"
#include "render/palette.h"
#include "render/tiles.h"

#define DOOM_STATE (SCRATCH_DOOM[0])
#define SKY_STAGE  8
#define W_CELLS    26            // the arena inside its walls: 1..26, 1..15
#define H_CELLS    15

u8 sky_room = SKY_OFF;
#define SKY_BYTES 22
u8 sk_bytes[SKY_BYTES];          // not static: the test reads it
#define sk_beaten (sk_bytes[1])  // run_state.bosses_beaten as the fight began
#define sk_time   (sk_bytes[2])  // the frame last drawn
#define sk_x      (sk_bytes[3])  // the cell scan
#define sk_y      (sk_bytes[4])
#define sk_art    (sk_bytes[5])  // tiles uploaded, SKY_TILES when done
#define sk_near   (sk_bytes[6])  // the next near speck to move, and how far
#define sk_near_y (sk_bytes[7])  // the ones behind it have moved
#define sk_far    (sk_bytes[8])
#define sk_far_y  (sk_bytes[9])
#define sk_lit_n  (sk_bytes[10]) // specks showing
#define sk_lit_f  (sk_bytes[11])
#define sk_level  (sk_bytes[12]) // the dark, 0 (his room's own) to NIGHT
#define sk_wall   (sk_bytes[13]) // 0..2
#define sk_clock  (sk_bytes[14])
#define sk_dying  (sk_bytes[15]) // 0 alive, 1 the art turns, 2.. the floor returns
#define sk_hold   (sk_bytes[16])
#define sk_pick   (*(u16 *)&sk_bytes[17])  // the return's place in its order
#define sk_left   (*(u16 *)&sk_bytes[19])
#define sk_glow   (sk_bytes[21])

// ------------------------------------------------------------ the specks

// One pixel each. Near ones are colour 3, far ones colour 0: two dull greys,
// never a bullet's shape or colour. Near ones move three times as fast, and
// no near one is in a far one's column or the next: they pass, never touch.
#define NEAR 13
#define FAR  21
static const u8 sx[NEAR + FAR] = {
    17, 32, 63, 60, 26, 62, 49, 34, 13, 3, 48, 54, 28,
    37, 23, 38, 46, 11, 39, 21, 51, 45, 7, 52, 44, 11,
    10, 23, 58, 43, 20, 57, 7, 9,
};
static const u8 sy[NEAR + FAR] = {
    8, 15, 57, 48, 12, 3, 55, 29, 40, 1, 27, 3, 56,
    2, 37, 36, 47, 56, 50, 21, 44, 58, 61, 62, 0, 32,
    2, 44, 41, 53, 57, 28, 38, 9,
};
#define NEAR_BEATS 15            // steps a pixel: 1 a frame, 2 in Act IV
#define FAR_BEATS  24            // every other frame, in every act

static u8 speck_y(u8 i) {
    if (i < NEAR) return (u8)(sy[i] + sk_near_y + (i < sk_near)) & 63;
    return (u8)(sy[i] + sk_far_y + ((u8)(i - NEAR) < sk_far)) & 63;
}

static u8 lit(u8 i) {
    return i < NEAR ? i < sk_lit_n : (u8)(i - NEAR) < sk_lit_f;
}

// Set or clear speck i's pixel at row y.
static void dot(u8 i, u8 y, u8 on) {
    volatile u8 *p = (volatile u8 *)(0x9000u
        + ((u16)(SKY_TILE + ((y >> 3) << 3) + (sx[i] >> 3)) << 4) + ((y & 7) << 1));
    u8 b = (u8)(0x80u >> (sx[i] & 7)), v;
    // Field 2 is plane 1 alone: a near speck adds plane 0, a far one drops 1.
    if (i >= NEAR) { ++p; on = !on; }
    __critical {
        VBK_REG = 1;
        while (STAT_REG & 2) ;
        v = *p;
        VBK_REG = 0;
    }
    v = on ? (u8)(v | b) : (u8)(v & (u8)~b);
    __critical {
        VBK_REG = 1;
        while (STAT_REG & 2) ;
        *p = v;
        VBK_REG = 0;
    }
}

// Tile n as it stands. `turned`: its field in colour 1 (the return).
static void art(u8 n, u8 turned) {
    u8 buf[16];
    u8 i, y, b, col = n & 7, row = n >> 3;
    for (i = 0; i < 16; i += 2) {
        buf[i] = turned ? 0xFF : 0;
        buf[(u8)(i + 1)] = turned ? 0 : 0xFF;
    }
    for (i = 0; i < NEAR + FAR; ++i) {
        if ((sx[i] >> 3) != col || !lit(i)) continue;
        y = speck_y(i);
        if ((y >> 3) != row) continue;
        y = (u8)((y & 7) << 1);
        b = (u8)(0x80u >> (sx[i] & 7));
        if (i < NEAR) { buf[y] |= b; buf[(u8)(y + 1)] |= b; }
        else { buf[y] &= (u8)~b; buf[(u8)(y + 1)] &= (u8)~b; }
    }
    VBK_REG = 1;
    set_bkg_data((u8)(SKY_TILE + n), 1, buf);
    VBK_REG = 0;
}

// Speck i one pixel down; one not lit yet lights here if there is room.
static void move(u8 i, u8 want) {
    u8 y = speck_y(i);
    if (lit(i)) dot(i, y, 0);
    else if (i < NEAR) {
        if (i != sk_lit_n || i >= want) return;
        ++sk_lit_n;
    } else {
        if ((u8)(i - NEAR) != sk_lit_f || (u8)(i - NEAR) >= want) return;
        ++sk_lit_f;
    }
    dot(i, (u8)(y + 1) & 63, 1);
}

static void drift_near(void) {
    if (sk_near < NEAR) move(sk_near, boss_act >= 2 ? NEAR : 4);
    if (++sk_near >= NEAR_BEATS) { sk_near = 0; ++sk_near_y; }
}

static void drift_far(void) {
    if (sk_far < FAR) move((u8)(NEAR + sk_far), boss_act >= 2 ? FAR : 4);
    if (++sk_far >= FAR_BEATS) { sk_far = 0; ++sk_far_y; }
}

// ------------------------------------------------------------ the light

#define NIGHT 6
#define DUSK  3                  // Act II
static const u16 field[NIGHT + 1] = {
    BGR555(6, 7, 10),            // boss_arena_floor_palette[2], the room's own
    BGR555(5, 6, 9), BGR555(4, 5, 8), BGR555(3, 4, 7),
    BGR555(2, 3, 6), BGR555(1, 2, 5), BGR555(0, 1, 4)
};
static u16 far_grey(void) {
    return sk_level > DUSK ? BGR555(6, 7, 10) : BGR555(8, 9, 12);
}
// Act IV breathes violet, 128 frames a breath.
static const u16 glow[4] = {
    BGR555(0, 1, 4), BGR555(1, 1, 5), BGR555(2, 1, 6), BGR555(3, 1, 7)
};

static u16 night(void) {
    return sk_glow ? glow[sk_glow] : field[sk_level];
}

// `day`: the plain floor's own light back, the sky still dark.
static void floor_light(u8 day) {
    u16 c[4];
    c[0] = far_grey();
    c[1] = night();
    c[2] = day ? boss_arena_floor_palette[2] : c[1];
    c[3] = boss_arena_floor_palette[3];
    boss_pal_step(BGPAL_FLOOR, c);
}

static void wall_colours(u16 *c, u8 dark) {
    u8 k;
    stage_pal_get_row(SKY_STAGE, 1, c);
    for (k = 0; k < 4 && dark; ++k)
        c[k] = (u16)(((c[k] >> 1) & 0x3DEF) + (dark == 1 ? (c[k] >> 2) & 0x1CE7 : 0));
}

static void wall_light(u8 dark) {
    u16 c[4];
    wall_colours(c, sk_wall);
    if (palette_bg_shadow[BGPAL_WALL][2] != c[2]) {
        // A room draw put the stage's back; anything else is not ours to touch.
        wall_colours(c, 0);
        if (palette_bg_shadow[BGPAL_WALL][2] != c[2]) return;
        sk_wall = 0;
    }
    if (sk_wall == dark) return;
    sk_wall = dark > sk_wall ? (u8)(sk_wall + 1) : (u8)(sk_wall - 1);
    wall_colours(c, sk_wall);
    boss_pal_step(BGPAL_WALL, c);
}

static void light(void) {
    u8 want = boss_act >= 2 ? NIGHT : boss_act ? DUSK : 0, g;
    u16 now = palette_bg_shadow[BGPAL_FLOOR][2];
    if (DOOM_STATE != DOOM_IDLE || DOOM_FLASH_ON) return;    // the Doom owns it
    if (now != night()) {
        if (now != boss_arena_floor_palette[2]) return;      // a wash, the pause
        // A room draw (the Pack): the plain floor, and maybe other tiles.
        sk_art = 0;
        floor_light(0);
        return;
    }
    if (sk_clock & 15) return;
    wall_light(boss_act >= 2 ? 2 : 0);
    if (sk_level != want) {
        if (sk_level < want) ++sk_level; else --sk_level;
        floor_light(0);
        return;
    }
    g = boss_act >= 3 ? (u8)(sk_clock >> 4) & 7 : 0;
    if (g > 3) g = (u8)(7 - g);
    if (g != sk_glow) { sk_glow = g; floor_light(0); }
}

// ------------------------------------------------------------ the cells

static volatile u8 *at(u8 x, u8 y) {
    return (volatile u8 *)(0x9800u + ((u16)ROOM_BG_MAP_Y(y) << 5) + ROOM_BG_MAP_X(x));
}

static u8 peek(u8 bank, u8 x, u8 y) {
    volatile u8 *p = at(x, y);
    u8 v;
    __critical {
        VBK_REG = bank;
        while (STAT_REG & 2) ;
        v = *p;
        VBK_REG = 0;
    }
    return v;
}

static void put(u8 x, u8 y, u8 t, u8 a) {
    volatile u8 *p = at(x, y);
    __critical {
        VBK_REG = 0;
        while (STAT_REG & 2) ;
        *p = t;
        VBK_REG = 1;
        while (STAT_REG & 2) ;
        *p = a;
        VBK_REG = 0;
    }
}

static u8 is_sky(u8 x, u8 y) {
    return peek(1, x, y) == (0x08 | BGPAL_FLOOR)
        && (u8)(peek(0, x, y) - SKY_TILE) < SKY_TILES;
}

static void to_floor(u8 x, u8 y) {
    u8 t, a;
    if (!is_sky(x, y)) return;
    room_floor_cell(x, y, &t, &a);
    put(x, y, t, a);
}

// A cell in the plain floor's colours becomes sky; a patch, a safe cell or a
// boss's own tile never does. So every module that puts floor back (a rift
// closing, the Doom's end, the Pack) needs to know nothing of the sky.
static void to_sky(u8 x, u8 y) {
    u8 t;
    if (peek(1, x, y) != BGPAL_FLOOR) return;
    t = peek(0, x, y);
    if (t != BGT_FLOOR && t != BGT_FLOOR2 && t != BGT_FLOOR3) return;
    put(x, y, (u8)(SKY_TILE + ((y & 7) << 3) + (x & 7)), 0x08 | BGPAL_FLOOR);
}

// Lines left before VBlank, or already past one that this pass has missed.
#define SPARE_LY 112u
#define SPARE() (LY_REG < SPARE_LY || LY_REG >= 144u)

static void scan(void) {
    u8 n, omen = DOOM_STATE == DOOM_OMEN;
    for (n = 0; n < (omen ? 20 : 10) && (omen || SPARE()); ++n) {
        if (omen) to_floor(sk_x, sk_y); else to_sky(sk_x, sk_y);
        if (++sk_x > W_CELLS) {
            sk_x = 1;
            if (++sk_y > H_CELLS) sk_y = 1;
        }
    }
}

// ------------------------------------------------------------ the return

#define RETURN_CELLS ((u16)W_CELLS * H_CELLS)
#define RETURN_BEAT  30
#define RETURN_STEPS 511u        // a 9-bit LFSR: every cell once, scattered

static void give_back(void) {
    u8 n;
    // The kill's own flash and the doors put the stage's colours back.
    if (palette_bg_shadow[BGPAL_FLOOR][2] == boss_arena_floor_palette[2]
        && palette_bg_shadow[BGPAL_FLOOR][1] != night())
        floor_light(sk_dying >= 2);
    if (sk_dying == 1) {
        // The sky's field moves to colour 1, which is as dark, so that colour
        // 2 can be the floor's own again: nothing changes on screen.
        for (n = 0; n < 4; ++n) art(sk_art++, 1);
        // The opening doors repaint the arena's east side plain, and an omen
        // the whole of it: under the sky again, a row a draw, while the two
        // still look alike. Else all of it would light up at once.
        if (sk_y <= H_CELLS) {
            for (n = 1; n <= W_CELLS; ++n) to_sky(n, sk_y);
            ++sk_y;
        }
        if (sk_art < SKY_TILES) return;
        floor_light(1);
        sk_dying = 2;
        return;
    }
    for (n = 0; n < 5 && sk_left; ++n, --sk_left) {
        u16 k = (u16)(sk_pick - 1);
        u8 y = 1;
        sk_pick = sk_pick & 1 ? (sk_pick >> 1) ^ 0x110u : sk_pick >> 1;
        if (k >= RETURN_CELLS) continue;
        while (k >= W_CELLS) { k -= W_CELLS; ++y; }
        to_floor((u8)(k + 1), y);
    }
    if (!(sk_clock & 15)) wall_light(0);
    if (sk_left || sk_wall) return;
    // Whole again: a beat to see it, then the card.
    if (++sk_dying < 2 + RETURN_BEAT) return;
    boss_pal_step(BGPAL_FLOOR, boss_arena_floor_palette);
    sky_room = SKY_OFF;
}

static u8 dead(void) {
    // The kill the run counted. Never what is in his slot: a companion moves
    // every slot by one.
    return run_state.bosses_beaten != sk_beaten;
}

static u8 mine(void) {
    if (sky_room == run_state.room_counter && procgen_current_room_is_boss) return 1;
    sky_room = SKY_OFF;
    return 0;
}

// ------------------------------------------------------------ outside

void unnamer_sky_begin(void) BANKED {
    u8 i;
    for (i = 0; i < SKY_BYTES; ++i) sk_bytes[i] = 0;
    sk_beaten = run_state.bosses_beaten;
    sk_x = sk_y = 1;
    sk_hold = SKY_HOLD;
    sk_left = RETURN_STEPS;
    sk_pick = 1;
    sky_room = run_state.room_counter;
}

void unnamer_sky_draw(void) BANKED {
    u8 n;
    if (!mine()) return;
    if ((u8)sys_time == sk_time) return;     // a hit-stop draws twice a frame
    sk_time = (u8)sys_time;
    ++sk_clock;
    if (sk_dying) { give_back(); return; }
    if (dead()) {
        if (!sk_level) { sky_room = SKY_OFF; return; }
        boss_doom_cancel_now();
        boss_floor_clear_all();
        // His creatures and their shots go with him.
        for (n = 0; n < MAX_ENTITIES; ++n)
            if ((entities[n].flags & EF_ACTIVE) && (entities[n].type == ENT_ENEMY
                    || (entities[n].type == ENT_PROJECTILE && !(entities[n].flags & EF_PLAYER_PROJ))))
                entity_kill(n);
        sk_dying = 1;
        sk_art = 0;
        sk_y = 1;
        return;
    }
    if (ub_force == 0xFF) return;            // tests: the bare fight
    if (!boss_act) return;
    light();
    if (sk_art < SKY_TILES) {
        art(sk_art++, 0);
        art(sk_art++, 0);
        return;
    }
    // The rest only in a frame with time to spare: a loop pass this close to
    // its VBlank would miss it, and the fight would slow for the scenery.
    if (DOOM_STATE == DOOM_OMEN) { scan(); return; }
    if (sk_clock & 1) scan();
    else if (!SPARE()) return;
    else drift_far();
    for (n = boss_act >= 3 ? 2 : 1; n && SPARE(); --n) drift_near();
}

u8 unnamer_sky_returning(void) BANKED {
    if (sky_room == SKY_OFF || !mine() || !dead() || !sk_level || !sk_hold) return 0;
    --sk_hold;
    player.iframes = 30;
    return 1;
}

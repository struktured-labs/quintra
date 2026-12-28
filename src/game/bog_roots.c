#pragma bank 70   /* pinned: the empty upper half of the cartridge (#1899) */
// Bogheart's root web (#1905). See bog_roots.h.
#include <gb/gb.h>
#include <gb/cgb.h>

#include "audio/floor_sfx.h"
#include "audio/sfx.h"
#include "core/types.h"
#include "game/bog_roots.h"
#include "game/bogheart.h"
#include "game/boss_doom.h"
#include "game/player.h"
#include "game/room.h"
#include "game/run_state.h"
#include "game/spawn_reach.h"
#include "render/hud.h"
#include "render/palette.h"
#include "render/tiles.h"

#include "game/bog_roots_tiles_gen.h"

#define BR_TILE 30               // bank-1 BG 30..41: the crack's six, the web's six
#define ART_CRACK 0
#define ART_SAP   1              // thin, then full
#define ART_ROOT  3              // two lashes

u8 br_stage;
u8 web_t;
u8 br_n;
u8 br_drawn;                     // cells that show this stage's picture
static u8 br_rate;               // cells a tick
static u8 br_stay;               // how long this act's hero strand stays
#define MINE 0x80                // web_x: a cell of the hero's own strand
static u16 br_pal[4];            // the room's own BGPAL_CRACK

// ------------------------------------------------------------ the web

// Directions, clockwise from north.
#define N  0
#define NE 1
#define E  2
#define SE 3
#define S  4
#define SW 5
#define W  6
#define NW 7
static const i8 dir_x[8] = { 0, 1, 1, 1, 0, -1, -1, -1 };
static const i8 dir_y[8] = { -1, -1, 0, 1, 1, 1, 0, -1 };
#define SEG(dir, len) ((u8)((u8)(len) << 3 | (dir)))
#define FAR 15

// A strand grows a tile a round, after `wait` rounds, through three straight
// runs. All of them live in the flood queue, inside one call.
typedef struct { u8 x, y, wait, in, seg[3]; } strand_t;
#define STRANDS 16
#define SD ((strand_t *)SCRATCH_ROOTS)
#define SEEN (SCRATCH_ROOTS + STRANDS * sizeof(strand_t))   // 16 rows of 4 bytes
static u8 sd_n;

static void strand(u8 x, u8 y, u8 wait, u8 s0, u8 s1, u8 s2) {
    strand_t *s;
    if (sd_n == STRANDS) return;
    s = &SD[sd_n++];
    s->x = x; s->y = y; s->wait = wait; s->in = 0xFF;
    s->seg[0] = s0; s->seg[1] = s1; s->seg[2] = s2;
}

// Shapes 0..3 run straight (by direction & 3), 4..11 bend by an eighth, 12 is
// the plus. Which art and which flips each wears:
#define FX 0x20
#define FY 0x40
static const u8 shape_art[13] = { 0, 2, 1, 2, 3, 3, 3, 3, 4, 4, 4, 4, 5 };
static const u8 shape_flip[13] = { 0, FX, 0, 0, 0, FX, FY, FX | FY, 0, FY, FX, FX | FY, 0 };

static u8 shape(u8 in, u8 out) {
    u8 a = (u8)((in + 4) & 7), c, g;
    if (in == out) return (u8)(out & 3);
    c = (a & 1) ? out : a;               // the edge it touches
    g = (a & 1) ? a : out;               // the corner
    if (c == N) return g == SW ? 5 : 4;
    if (c == S) return g == NW ? 7 : 6;
    if (c == W) return g == NE ? 9 : 8;
    return g == NW ? 11 : 10;
}

// The hero's strand is the first; the web is laid as if they stood in the
// arena's west half (`mirror` turns it round) and tied off by the act.
static void plan(u8 hx, u8 hy, u8 act) {
    u8 d, near, col = 11;
    u8 side = hy <= 8, corner = !side && hx <= 8;
    sd_n = 0;
    if (side) {                          // beside the heart
        near = (u8)(8 - hx);
        strand(8, hy, 0, SEG(W, FAR), 0, 0);
        d = hy > 4 ? 8 : (u8)(hy + 4);
        strand(8, d, 0, SEG(SW, hy + 5 - d), SEG(W, FAR), 0);
        strand(5, (u8)(hy + 6), 5, SEG(S, 4), 0, 0);
        if (hy > 5) strand(8, (u8)(hy - 4), 0, SEG(NW, 1), SEG(W, FAR), 0);
        if (act) {
            strand(13, 9, 1, SEG(S, FAR), 0, 0);
            strand(19, 9, 1, SEG(SE, FAR), 0, 0);
        }
    } else if (corner) {
        u8 a = (u8)(8 - hx), b = (u8)(hy - 9);
        near = (u8)(a + b);
        if (a > b) strand(8, 9, 0, SEG(W, a - b), SEG(SW, FAR), 0);
        else strand(8, 9, 0, SEG(S, b - a), SEG(SW, FAR), 0);
        col = hx > 6 ? (u8)(hx + 5) : 11;
        strand(col, 9, 0, SEG(S, FAR), 0, 0);
        strand((u8)(col + 1), 12, 5, SEG(E, 4), 0, 0);
        a = hy > 13 ? 8 : (u8)(hy - 5);
        strand(8, a, 0, SEG(W, FAR), 0, 0);
        if (act) strand(19, 9, 1, SEG(SE, FAR), 0, 0);
    } else {                             // under the heart
        u8 w = (u8)(hx - 5), x = hx < 12 ? 8 : (u8)(hx - 4);
        near = (u8)(hy - 9);
        col = hx;
        strand(hx, 9, 0, SEG(S, FAR), 0, 0);
        strand(x, 9, 0, SEG(SW, x - w), SEG(S, 3), SEG(SW, FAR));
        strand((u8)(hx + 4), 9, 0, SEG(SE, 1), SEG(S, 3), SEG(SE, FAR));
        strand((u8)(w - 1), 12, 5, SEG(W, 4), 0, 0);
        strand((u8)(hx + 6), 12, 5, SEG(E, 4), 0, 0);
        if (act) {
            strand(8, 4, 1, SEG(W, 3), SEG(NW, FAR), 0);
            strand(8, 6, 1, SEG(W, 2), SEG(SW, FAR), 0);
        }
    }
    if (!act) return;
    strand(19, 4, 1, SEG(E, 3), SEG(NE, FAR), 0);
    strand(19, 6, 1, SEG(E, 2), SEG(SE, FAR), 0);
    // The rings, by their distance from the heart's foot: three tiles or more
    // from the hero's (`near`), the second one three from the first.
    if (near > 9) { d = 4; near = 1; }
    else if (near > 3) { d = (u8)(near - 3); near = d >= 3 ? (u8)(d - 3) : 0xFF; }
    else if (near == 3) { d = 6; near = 0; }
    else { d = (u8)(near + 3); near = near ? 0xFF : 6; }
    for (hy = 6; ; hy = 9) {
        strand(col, (u8)(9 + d), hy, SEG(W, col - 8), SEG(NW, d), SEG(N, FAR));
        strand((u8)(col + 1), (u8)(9 + d), hy, SEG(E, 18 - col), SEG(NE, d), SEG(N, FAR));
        if (hy == 9 || act < 2) break;
        if (near == 0xFF) {              // no room for another below him: its sides
            d = d > 3 ? 1 : (u8)(d + 4);
            strand((u8)(8 - d), 10, 9, SEG(N, FAR), 0, 0);
            strand((u8)(19 + d), 10, 9, SEG(N, FAR), 0, 0);
            break;
        }
        d = near;
    }
}

static const u8 bit[8] = { 1, 2, 4, 8, 16, 32, 64, 128 };

static void lay(u8 act) {
    u8 hx = (u8)((player.x + 8) >> 3), hy = (u8)((player.y + 12) >> 3);
    u8 mirror, round, i, k, cw = BR_CLEAR, ch = BR_CLEAR, busy;
    if (hx < 1) hx = 1;
    if (hx > 26) hx = 26;
    if (hy < 1) hy = 1;
    if (hy > 15) hy = 15;
    mirror = hx > 13;
    if (mirror) hx = (u8)(27 - hx);
    for (i = 0; i < 64; ++i) SEEN[i] = 0;
    br_n = 0;
    plan(hx, hy, act);
    // Along the hero's own strand two tiles are enough.
    if (hy <= 8) cw = 2;
    else if (hx > 8) ch = 2;
    for (round = 0; round < 40; ++round) {
        strand_t *s = SD;
        busy = 0;
        for (i = 0; i < sd_n; ++i, ++s) {
            u8 x = s->x, y = s->y, seg, dir, sh, px;
            if (s->wait == 0xFF) continue;
            busy = 1;
            if (s->wait) { --s->wait; continue; }
            if (x < 1 || x > 26 || y < 1 || y > 15
                || (x > 8 && x < 19 && y < 9)) {      // the wall, or the heart
                s->wait = 0xFF;
                continue;
            }
            for (k = 0; k < 3 && s->seg[k] < 8; ++k) ;
            seg = k < 3 ? s->seg[k] : 0;
            dir = seg ? (u8)(seg & 7) : s->in;
            if (dir == 0xFF) { s->wait = 0xFF; continue; }
            if (s->in == 0xFF) s->in = dir;
            px = mirror ? (u8)(27 - x) : x;
            {
                u8 *m = &SEEN[(u8)((y << 2) + (px >> 3))], b = bit[px & 7];
                u8 dx = x > hx ? (u8)(x - hx) : (u8)(hx - x);
                u8 dy = y > hy ? (u8)(y - hy) : (u8)(hy - y);
                sh = mirror ? shape((u8)((8 - s->in) & 7), (u8)((8 - dir) & 7))
                            : shape(s->in, dir);
                if (i && dx <= cw && dy <= ch) {
                    ;                                  // the hero's way out
                } else if (*m & b) {
                    // A ring over a strand: the plus.
                    for (k = 0; k < br_n; ++k)
                        if ((web_x[k] & 31) == px && (web_yk[k] & 15) == y) {
                            u8 old = (u8)(web_yk[k] >> 4);
                            if ((old == 0 && sh == 2) || (old == 2 && sh == 0))
                                web_yk[k] = (u8)(12 << 4 | y);
                            break;
                        }
                } else if (br_n < BR_CELLS) {
                    *m |= b;
                    web_x[br_n] = i ? px : (u8)(px | MINE);
                    web_yk[br_n] = (u8)(sh << 4 | y);
                    ++br_n;
                }
            }
            if (!seg) { s->wait = 0xFF; continue; }
            for (k = 0; s->seg[k] < 8; ++k) ;
            s->seg[k] = (u8)(seg - 8);
            s->in = dir;
            s->x = (u8)(x + dir_x[dir]);
            s->y = (u8)(y + dir_y[dir]);
        }
        if (!busy) break;
    }
}

// ------------------------------------------------------------ drawing

static void art(u8 slot, u8 look) {
    VBK_REG = 1;
    set_bkg_data((u8)(BR_TILE + slot), BR_SHAPES, br_art[look]);
    VBK_REG = 0;
}

static void put(u8 x, u8 y, u8 t, u8 a) {
    VBK_REG = 1;
    set_bkg_tiles(x, y, 1, 1, &a);
    VBK_REG = 0;
    set_bkg_tiles(x, y, 1, 1, &t);
}

// Cell i as the crack (0), or as the web over it (1): sap, root or limp.
static void draw(u8 i, u8 web) {
    u8 k = (u8)(web_yk[i] >> 4);
    put(web_x[i] & 31, (u8)(web_yk[i] & 15),
        (u8)(BR_TILE + shape_art[k] + (web ? BR_SHAPES : 0)),
        (u8)(0x08 | shape_flip[k] | (web ? 5 : BGPAL_CRACK)));
}

static void floor(u8 i) {
    u8 t, a, x = web_x[i] & 31, y = (u8)(web_yk[i] & 15);
    room_floor_cell(x, y, &t, &a);
    put(x, y, t, a);
}

// In VBlank (#1713), and in the next one even when the pass ran late.
static void crack_load(const u16 *c) {
    boss_pal_step(BGPAL_CRACK, c);
    PALETTE_BG_NOW();
}

// The crack slot glows ember on the arena's own floor shade.
static void ember(void) {
    u16 c[4];
    c[0] = palette_bg_shadow[BGPAL_FLOOR][2];
    c[1] = 0x0868;                       // scorched brown
    c[2] = 0x0D3A;
    c[3] = 0x2B1F;                       // ember
    crack_load(c);
}

static void begin(u8 stage, u8 ticks) {
    br_stage = stage;
    web_t = ticks;
    br_drawn = 0;
}

static u8 warn(u8 t) { return RUN_IS_EASY() ? (u8)(t + (t >> 1)) : t; }

void bog_roots_reset(void) BANKED {
    br_stage = BR_NONE;
    br_n = 0;
}

void bog_roots_cast(u8 act) BANKED {
    static const u8 stay[4] = { BR_STAY_1, BR_STAY_2, BR_STAY_3, BR_STAY_4 };
    u8 k;
    br_stay = stay[act & 3];
    if (RUN_IS_EASY()) br_stay >>= 1;
    lay(act);
    br_rate = (u8)((br_n >> 5) + 1);
    for (k = 0; k < 4; ++k) br_pal[k] = palette_bg_shadow[BGPAL_CRACK][k];
    ember();
    art(0, ART_CRACK);
    begin(BR_CRACKS, warn(BR_CRACK));
    sfx_floor_wind_big((u8)(warn(BR_CRACK) + warn(BR_SAP)));   // #1903
}

// The rest has withered: the slot is the room's again. `mine` keeps the
// hero's strand.
static void withered(u8 mine) {
    if (br_stage != BR_STAYS) crack_load(br_pal);
    br_stage = BR_NONE;
    if (mine) begin(BR_STAYS, br_stay);
}

// Cell i is floor again.
static u8 gone(u8 i) {
    if (web_x[i] & MINE) return 0;
    return br_stage == BR_STAYS || (br_stage == BR_LIMPS && i < br_drawn);
}

void bog_roots_clear(void) BANKED {
    u8 i;
    if (!br_stage) return;
    if (br_stage < BR_ROOTS) sfx_floor_stop();
    for (i = 0; i < br_n; ++i)
        if (!gone(i)) floor(i);
    withered(0);
}

void bog_roots_repaint(u8 x, u8 y, u8 w, u8 h) BANKED {
    u8 i;
    if (!br_stage) return;
    if (!w) {
        if (br_stage != BR_STAYS) ember();
        art(0, ART_CRACK);
        art(BR_SHAPES, br_stage >= BR_ROOTS ? ART_ROOT : ART_SAP + 1);
    }
    for (i = 0; i < br_n; ++i) {
        u8 web = br_stage > BR_FILLS || (br_stage == BR_FILLS && i < br_drawn);
        if (w && ((u8)((web_x[i] & 31) - x) >= w || (u8)((web_yk[i] & 15) - y) >= h)) continue;
        if (br_stage == BR_CRACKS && i >= br_drawn) break;
        if (gone(i)) continue;
        draw(i, web);
    }
}

// The hero's feet: four points, so a root's edge at the toes counts and a
// gap three tiles wide leaves 18 px to stand in.
static u8 touch(void) {
    u8 x0 = (u8)((player.x + 5) >> 3), x1 = (u8)((player.x + 10) >> 3);
    u8 y0 = (u8)((player.y + 10) >> 3), y1 = (u8)((player.y + 13) >> 3);
    u8 i;
    for (i = 0; i < br_n; ++i) {
        u8 x = web_x[i], y;
        if (br_stage > BR_ROOTS && !(x & MINE)) continue;
        x &= 31;
        if (x != x0 && x != x1) continue;
        y = (u8)(web_yk[i] & 15);
        if (y == y0 || y == y1) return 1;
    }
    return 0;
}

static void lash(void) {
    if (!(web_t & 7)) art(BR_SHAPES, (web_t & 8) ? ART_ROOT : ART_ROOT + 1);
}

u8 bog_roots_tick(void) BANKED {
    u8 k;
    if (!br_stage) return 0;
    switch (br_stage) {
    case BR_CRACKS:
    case BR_FILLS:
        for (k = 0; k < br_rate && br_drawn < br_n; ++k, ++br_drawn)
            draw(br_drawn, br_stage == BR_FILLS);
        if (br_stage == BR_FILLS && !(web_t & 7))
            art(BR_SHAPES, (web_t & 8) ? ART_SAP : ART_SAP + 1);
        --web_t;
        // A held heart (Stop, a hit-stop) holds its pulses too.
        sfx_floor_left = br_stage == BR_CRACKS ? (u8)(web_t + warn(BR_SAP)) : web_t;
        if (web_t) return 0;
        if (br_stage == BR_CRACKS) {
            art(BR_SHAPES, ART_SAP);
            begin(BR_FILLS, warn(BR_SAP));
            return 0;
        }
        art(BR_SHAPES, ART_ROOT);
        sfx_floor_strike_big();
        room_shake(1, 10);
        begin(BR_ROOTS, BR_LIVE);
        return 0;
    case BR_ROOTS:
        lash();
        k = touch();
        if (--web_t == 0) begin(BR_LIMPS, BR_LIMP);
        return k ? BR_TICK_HURT : 0;
    case BR_STAYS:
        if (web_t > BR_WILT) {
            lash();
            --web_t;
            return touch() ? BR_TICK_HURT : 0;
        }
        if (web_t == BR_WILT) art(BR_SHAPES, ART_SAP);
        if (--web_t) return 0;
        for (k = 0; k < br_n; ++k)
            if (!gone(k)) floor(k);
        withered(0);
        return BR_TICK_DONE;
    default:
        // BR_LIMPS: the web goes back into the ground, all but his strand.
        lash();
        for (k = 0; k < (u8)((br_n >> 4) + 1) && br_drawn < br_n; ++k, ++br_drawn)
            if (!(web_x[br_drawn] & MINE)) floor(br_drawn);
        k = touch() ? BR_TICK_HURT : 0;
        if (--web_t) return k;
        withered(1);
        return (u8)(k | BR_TICK_DONE);
    }
}

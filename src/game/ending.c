#pragma bank 36
// Animated ending (#326). Spec: docs/superpowers/specs/2026-11-10-animated-ending.md
//
// Void Lord ending, 960 frames (16 s at 60 fps):
//   0   approach   five champions walk in under the night Rift
//   180 sparks     each releases a spark that rises to orbit the Rift
//   360 bind       the sparks close in; the Rift shrinks in three tile swaps
//   510 seal       the Rift collapses to one white star; the sky lifts
//   630 sunrise    17-step palette ramp, the sun rises behind the hills
//   810 regroup    the champions line up; the middle one waves
// When Hexa Dragmar is ready, a sixth, magenta spark slips out of the seal
// and waits over the hills. When it is not, the ending says what is missing.
//
// Hexa coda, 480 frames: the dawn lineup; the magenta spark comes down, the
// five sparks rise to meet it, and all six circle the sun.
//
// Everything is a pure function of ending_frame except the two incremental
// BG updates (Rift step and palette ramp), which remember what is on screen.

#include <gb/gb.h>
#include <gb/cgb.h>
#include <gbdk/console.h>

#include "render/obj_band.h"
#include "core/types.h"
#include "game/ending.h"
#include "game/spawn_reach.h"
#include "render/ending_art.h"
#include "render/palette.h"
#include "render/tiles.h"

// Scene state borrows the room-build flood queue (spawn_reach.h), like Game
// Over: the WRAM stack reserve sits at its floor. ending_start rebuilds all
// of it, and SCREEN_VICTORY builds no room while it plays. Tests find
// ending_frame at _reach_queue + 266.
#define ending_kind   (SCRATCH_ENDING[2])
#define ending_flags  (SCRATCH_ENDING[3])
#define rift_shown    (SCRATCH_ENDING[4])
#define ramp_shown    (SCRATCH_ENDING[5])
#define ramp_slot     (SCRATCH_ENDING[6])
#define text_shown    (SCRATCH_ENDING[7])
#define text_pending  (SCRATCH_ENDING[8])  // rows still to draw (bit per row)

// Object slots.
#define OAM_CHAMP 0      // 5 x 4
#define OAM_SPARK 20     // five class sparks
#define OAM_SIXTH 25     // Dragmar's magenta spark
#define OAM_STAR  26     // the sealed Rift
#define OAM_SUN   27     // 3 x 3
#define OAM_USED  36

#define OBJ_PAL_STAR    0
#define OBJ_PAL_MAGENTA 6
#define OBJ_PAL_SUN     7

#define HIDE_Y 0xF0      // screen y that is below the visible area

// Arc where the champions stop (top-left of each 16x16), and the regroup line.
// #1225: the outer pair stands at 104 (bottom line 119, just above the text
// on row 15), below any line a drawn sun row reaches (see SUN_ROW_CUT), so a
// sun row shares a line with at most the centre and inner three: 6 + 3 OBJs.
static const u8 champ_x[5]  = { 20, 46, 72, 98, 124 };
static const u8 champ_y[5]  = { 104, 96, 92, 96, 104 };
static const u8 line_x[5]   = { 40, 56, 72, 88, 104 };
static const u8 walk_in[5]  = { 20, 10, 0, 10, 20 };
#define LINE_Y 100

// The Rift centre and the sun, as 8x8 top-left coordinates.
#define RIFT_CX 76
#define RIFT_CY 48
#define SUN_X 68
#define SUN_LOW_Y 92
#define SUN_HIGH_Y 60
#define SUN_CX 76
#define SUN_CY 68
// A sun row whose top is below this line is not drawn: under the sun the
// hill's outline and fill (BG colours 1-3, lines 99-111) cover it, and the
// ground below (colour 0) would show it under the hill (#1225).
#define SUN_ROW_CUT 96
// The outer pair joins the dawn hop on a hop-cycle start once the sun's
// bottom row has cleared their hop (sun y 74, bottom line 97; a hop lifts
// their top to 98 at most).
#define OUTER_HOP_FROM 704

// sin(2*pi*i/32) * 64.
static const i8 sin32[32] = {
    0, 12, 24, 36, 45, 53, 59, 63, 64, 63, 59, 53, 45, 36, 24, 12,
    0, -12, -24, -36, -45, -53, -59, -63, -64, -63, -59, -53, -45, -36, -24, -12,
};
// A small hop: up and down over 16 frames, then 16 frames on the ground.
static const u8 hop[32] = {
    0, 1, 2, 3, 4, 5, 5, 6, 6, 5, 5, 4, 3, 2, 1, 0,
    0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
};

static i16 orbit_x(u8 cx, u8 r, u8 ang) {
    return (i16)cx + (i16)(((i16)sin32[(u8)((u8)(ang + 64) >> 3)] * (i16)r) >> 6);
}

static i16 orbit_y(u8 cy, u8 r, u8 ang) {
    return (i16)cy + (i16)(((i16)sin32[(u8)(ang >> 3)] * (i16)r) >> 6);
}

// a + (b - a) * t / 64, t in 0..64.
static i16 lerp64(i16 a, i16 b, u8 t) {
    return (i16)(a + (((b - a) * (i16)t) >> 6));
}

static void obj_at(u8 id, i16 x, i16 y) {
    if (x < -8 || x >= 168 || y < -16 || y >= 144) {
        move_sprite(id, 0, 0);
        return;
    }
    move_sprite(id, (u8)(x + 8), (u8)(y + 16));
}

static void champ_at(u8 i, i16 x, i16 y, u8 walk) {
    u8 id = (u8)(OAM_CHAMP + i * 4);
    u8 base = (u8)((walk ? SPR_CLASS_WALK_BASE : SPR_CLASS_BASE) + i * SPR_CLASS_STRIDE);
    u8 part;
    for (part = 0; part < 4; ++part) {
        set_sprite_tile((u8)(id + part), (u8)(base + part));
        obj_at((u8)(id + part), (i16)(x + ((part & 1) ? 8 : 0)),
               (i16)(y + ((part & 2) ? 8 : 0)));
    }
}

static void spark_at(u8 id, i16 x, i16 y, u8 pose) {
    set_sprite_tile(id, pose ? ENDING_OBJ_SPARK_B : ENDING_OBJ_SPARK_A);
    obj_at(id, x, y);
}

static void sun_at(i16 y) {
    u8 t;
    for (t = 0; t < 9; ++t) {
        i16 ty = (i16)(y + (t / 3) * 8);
        if (ty > SUN_ROW_CUT) move_sprite((u8)(OAM_SUN + t), 0, 0);
        else obj_at((u8)(OAM_SUN + t), (i16)(SUN_X + (t % 3) * 8), ty);
    }
}

static void park_all(void) {
    u8 i;
    for (i = 0; i < 40; ++i) move_sprite(i, 0, 0);
}

// ---------------------------------------------------------------- BG updates

// Written straight to BCPD, never through palette_bg_load: its room heal
// re-commits every dirty slot at the top of VBlank, and a ramp step that
// dirtied four slots ran that commit into the next frame (a dropped frame per
// step). The caller only writes inside VBlank.
static void ramp_load(u8 step, u8 slot) {
    const u8 *src = (const u8 *)&ending_ramp[((u16)step * ENDING_RAMP_SLOTS + slot) * 4];
    u8 n = 8;
    rBCPS = (u8)(0x80 | (slot << 3));
    do { rBCPD = *src++; } while (--n);
}

static u8 in_vblank(void) {
    return (LY_REG >= 144u && LY_REG < 152u) ? 1 : 0;
}

static void rift_show(u8 step) {
    set_bkg_tiles(ENDING_RIFT_X, ENDING_RIFT_Y, 2, ENDING_RIFT_ROWS,
                  &ending_rift[(u16)step * ENDING_RIFT_ROWS * 2]);
    rift_shown = step;
}

// One text row as a single 20-tile write: the scene's own row with font_min
// glyphs (space, 0-9, A-Z at tiles 0..36) over it, centred. Going through the
// console instead (gotoxy + putchar, one VRAM wait per glyph, four rows at a
// beat change) cost a dropped frame.
// No memcpy/strlen: the library copies link into always-mapped bank 0,
// which has almost no room left.
static void text_row(u8 row, const char *s) {
    u8 buf[20];
    u8 x;
    const u8 *src = &ending_map[(u16)row * 20];
    for (x = 0; x < 20; ++x) buf[x] = src[x];
    if (s) {
        const char *e = s;
        while (*e) ++e;
        x = (u8)((20 - (u8)(e - s)) >> 1);
        for (; *s && x < 20; ++s, ++x) {
            char c = *s;
            if (c >= 'A' && c <= 'Z') buf[x] = (u8)(11 + (c - 'A'));
            else if (c >= '0' && c <= '9') buf[x] = (u8)(1 + (c - '0'));
        }
    }
    // #1182: write while the LCD is away from this row. ending_step's
    // palette ramp can push the write out of VBlank, and a write while the
    // LCD draws these lines showed half the old line and half the new one
    // for a frame at every beat. A row is 8 lines and the write takes about
    // 2, so wait out the 8 lines above it and the row itself. Not with the
    // LCD off: ending_start draws its rows then, and LY reads 0.
    if (LCDC_REG & LCDCF_ON) {
        u8 top = (u8)(row << 3);
        while ((u8)(LY_REG - (u8)(top - 8u)) < 16u) {}
    }
    set_bkg_tiles(0, row, 20, 1, buf);
}

// ---------------------------------------------------------------- schedules

static u8 void_rift_target(u16 f) {
    if (f < 376) return 0;
    if (f < 408) return 1;
    if (f < 440) return 2;
    if (f < 510) return 3;
    return 4;
}

static u8 void_ramp_target(u16 f) {
    u16 s;
    if (f < 510) return 0;
    if (f < 630) {
        // The seal's soft lift: three steps toward dawn, then hold.
        s = (u16)((f - 510) / 20);
        return (u8)(s > 3 ? 3 : s);
    }
    s = (u16)(3 + (f - 630) / 12);
    return (u8)(s > 16 ? 16 : s);
}

// Text beat index for frame f; changes clear and redraw the text rows.
static u8 void_text_beat(u16 f) {
    if (f < 180) return 0;
    if (f < 360) return 1;
    if (f < 510) return 2;
    if (f < 630) return 3;
    if (f < 810) return 4;
    return 5;
}

// Slot k -> row: 0 the beat line, 1-2 the sixth-spark / hint lines on the
// ground, 3 the START prompt on the bottom row 17. It used to sit on row 0,
// touching the top edge and the beat line under it (#740); the window is off
// here, so row 17 is plain ground and the champions only cross it briefly.
#define TEXT_ROWS_ALL 0x0F
static const u8 text_row_y[4] = { 1, 15, 16, 17 };

// What the Void Lord ending shows on text row slot k (0..3) during beat.
static const char *void_line(u8 beat, u8 k) {
    static const char * const lines[6] = {
        "NINE COLOSSI FALL", "FIVE SPARKS RISE", "THE RIFT IS BOUND",
        "EVERY NAME REMAINS", "DAWN HAS A NAME", "QUINTRA ENDURES",
    };
    u8 ready = (u8)(ending_flags & ENDING_DRAGMAR_READY);
    if (k == 0) return lines[beat];
    if (k == 3) return beat == 0 ? "START SKIPS" : 0;
    if (beat == 4)
        // The sixth spark: Hexa Dragmar is either waiting or still asleep.
        return k == 1 ? "THE SIXTH SPARK" : (ready ? "STIRS BELOW" : "STILL SLEEPS");
    if (beat != 5) return 0;
    if (ready) return k == 1 ? "DRAGMAR AWAITS" : 0;
    // Name only what is missing. The real gate (victory.c dragmar_ready):
    // this run's Road Echo, found behind a secret wall, and any Stage Reaper
    // hunt cleared this run (#327).
    {
        const char *echo = (ending_flags & ENDING_HAS_ECHO) ? 0 : "SECRETS HIDE ECHOES";
        const char *reaper = (ending_flags & ENDING_HAS_REAPER) ? 0 : "SLAY A STAGE REAPER";
        if (k == 1) return echo ? echo : reaper;
        return echo ? reaper : 0;
    }
}

static const char *hexa_line(u8 beat, u8 k) {
    if (k == 0) return "SIX SPARKS UNBOUND";
    if (k == 1) return beat ? "DRAGMAR FALLS" : 0;
    if (k == 3) return beat ? 0 : "START SKIPS";
    return 0;
}

// Draw at most one pending text row per frame: two, on a beat that also
// starts the sunrise or the regroup, overran the frame on main 42ad7405.
static void text_service(u8 limit) {
    u8 k;
    for (k = 0; k < 4 && limit; ++k) {
        u8 bit = (u8)(1 << k);
        if (!(text_pending & bit)) continue;
        text_row(text_row_y[k], ending_kind == ENDING_HEXA_CODA
            ? hexa_line(text_shown, k) : void_line(text_shown, k));
        text_pending &= (u8)~bit;
        --limit;
    }
}

// ---------------------------------------------------------------- frames

static void void_frame(u16 f) {
    u8 i;
    // Champions.
    for (i = 0; i < 5; ++i) {
        i16 x = champ_x[i];
        i16 y = champ_y[i];
        u8 walk = 0;
        if (f < 630) {
            if (f < walk_in[i]) {
                y = HIDE_Y;
            } else {
                i16 py = (i16)(150 - (i16)((f - walk_in[i]) >> 1));
                if (py > y) {
                    y = py;
                    walk = (u8)((f >> 3) & 1);
                }
            }
        } else if (f < 810) {
            if (f >= OUTER_HOP_FROM || (i != 0 && i != 4))
                y = (i16)(y - hop[(u8)((u8)f + (u8)(i * 16)) & 31]);
        } else {
            u16 t = f - 810;
            if (t > 64) t = 64;
            x = lerp64(x, line_x[i], (u8)t);
            y = lerp64(y, LINE_Y, (u8)t);
            walk = (u8)(t < 64 ? ((f >> 3) & 1)
                : (i == 2 && f >= 880) ? ((f >> 3) & 1) : 0);
        }
        champ_at(i, x, y, walk);
    }
    // Class sparks.
    for (i = 0; i < 5; ++i) {
        u16 launch = (u16)(180 + i * 20);
        u8 r;
        u8 ang = (u8)(i * 51 + (u8)(f << 1));
        i16 tx, ty;
        if (f < launch || f >= 558) {
            move_sprite((u8)(OAM_SPARK + i), 0, 0);
            continue;
        }
        if (f < 360) r = 30;
        else if (f < 510) {
            u16 d = (f - 360) >> 3;
            r = (u8)(d > 18 ? 12 : 30 - d);
        } else {
            u16 d = (f - 510) >> 2;
            r = (u8)(d > 12 ? 0 : 12 - d);
        }
        tx = orbit_x(RIFT_CX, r, ang);
        ty = orbit_y(RIFT_CY, r, ang);
        if (f - launch < 64) {
            u8 t = (u8)(f - launch);
            tx = lerp64((i16)(champ_x[i] + 4), tx, t);
            ty = lerp64((i16)(champ_y[i] - 8), ty, t);
        }
        spark_at((u8)(OAM_SPARK + i), tx, ty, (u8)(((f >> 3) + i) & 1));
    }
    // The sealed Rift's star.
    if (f >= 536 && f < 660)
        spark_at(OAM_STAR, RIFT_CX, RIFT_CY, (u8)((f >> 3) & 1));
    else
        move_sprite(OAM_STAR, 0, 0);
    // Dragmar's spark slips out of the seal and waits over the hills.
    if ((ending_flags & ENDING_DRAGMAR_READY) && f >= 560) {
        u16 t = f - 560;
        i16 x = 132, y = (i16)(30 + ((f >> 4) & 1));
        if (t < 64) {
            x = lerp64(RIFT_CX, 132, (u8)t);
            y = lerp64(RIFT_CY, 30, (u8)t);
        }
        spark_at(OAM_SIXTH, x, y, (u8)((f >> 2) & 1));
    } else {
        move_sprite(OAM_SIXTH, 0, 0);
    }
    // The sun climbs from behind the hills.
    if (f >= 630) {
        u16 d = (f - 630) >> 2;
        sun_at((i16)(SUN_LOW_Y - (d > 32 ? 32 : d)));
    }
}

static void hexa_frame(u16 f) {
    u8 i;
    for (i = 0; i < 5; ++i)
        champ_at(i, line_x[i], LINE_Y,
                 (u8)((((f + i * 6) >> 4) & 3) == 0));
    // Six sparks around the sun, 43 angle units apart.
    {
        u8 ang = (u8)(5 * 43 + (u8)(f << 1));
        i16 tx = orbit_x(SUN_CX, 22, ang);
        i16 ty = orbit_y(SUN_CY, 22, ang);
        if (f < 180) {
            u8 t = (u8)(((u16)f * 91) >> 8);  // 0..63 over 180 frames
            tx = lerp64(RIFT_CX, tx, t);
            ty = lerp64(-8, ty, t);
        }
        spark_at(OAM_SIXTH, tx, ty, (u8)((f >> 2) & 1));
    }
    for (i = 0; i < 5; ++i) {
        u16 launch = (u16)(180 + i * 12);
        u8 ang = (u8)(i * 43 + (u8)(f << 1));
        i16 tx, ty;
        if (f < launch) {
            move_sprite((u8)(OAM_SPARK + i), 0, 0);
            continue;
        }
        tx = orbit_x(SUN_CX, 22, ang);
        ty = orbit_y(SUN_CY, 22, ang);
        if (f - launch < 64) {
            u8 t = (u8)(f - launch);
            tx = lerp64((i16)(line_x[i] + 4), tx, t);
            ty = lerp64(LINE_Y - 8, ty, t);
        }
        spark_at((u8)(OAM_SPARK + i), tx, ty, (u8)(((f >> 3) + i) & 1));
    }
}

// ---------------------------------------------------------------- entry points

void ending_start(u8 kind, u8 flags) BANKED {
    u8 i;
    ending_kind = kind;
    ending_flags = flags;
    ending_frame = 0;

    // A room palette heal armed in the kill's last frames would rewrite BG
    // slots 0-4 from the arena's shadow over the sky ramp (vignette.c and
    // class_select.c disarm it the same way).
    palette_bg_pending_commit = 0;
    palette_bg_dirty = 0;
    VBK_REG = 0;
    set_bkg_data(ENDING_BG_FIRST, ENDING_BG_COUNT, ending_bg_tiles);
    set_bkg_tiles(0, 0, 20, 18, ending_map);
    VBK_REG = 1;
    set_bkg_tiles(0, 0, 20, 18, ending_attr);
    set_sprite_data(ENDING_OBJ_FIRST, ENDING_OBJ_COUNT, ending_obj_tiles);
    VBK_REG = 0;

    // The coda opens on the finished dawn; the ending on the night Rift.
    ramp_shown = (kind == ENDING_HEXA_CODA) ? 16 : 0;
    // The first step goes through the shadow: the veil's end commits it.
    for (i = 0; i < ENDING_RAMP_SLOTS; ++i)
        palette_bg_load(i, &ending_ramp[((u16)ramp_shown * ENDING_RAMP_SLOTS + i) * 4]);
    ramp_slot = ENDING_RAMP_SLOTS;
    rift_show((kind == ENDING_HEXA_CODA) ? (ENDING_RIFT_STEPS - 1) : 0);

    tiles_load_all_class_sprites();
    palette_obj_cache_title();
    for (i = 0; i < 4; ++i) {
        obj_pal_cache[OBJ_PAL_STAR][i] = ending_obj_star_pal[i];
        obj_pal_cache[OBJ_PAL_MAGENTA][i] = ending_obj_magenta_pal[i];
        obj_pal_cache[OBJ_PAL_SUN][i] = ending_obj_sun_pal[i];
    }
    for (i = 0; i < 8; ++i) palette_obj_load(i, obj_pal_cache[i]);
    palette_obj_pending_commit = 0;

    park_all();
    for (i = 0; i < 20; ++i) set_sprite_prop(i, (u8)(i / 4 + 1));
    for (i = 0; i < 5; ++i)
        set_sprite_prop((u8)(OAM_SPARK + i), (u8)((i + 1) | S_BANK));
    set_sprite_prop(OAM_SIXTH, OBJ_PAL_MAGENTA | S_BANK);
    set_sprite_prop(OAM_STAR, OBJ_PAL_STAR | S_BANK);
    for (i = 0; i < 9; ++i) {
        set_sprite_tile((u8)(OAM_SUN + i), (u8)(ENDING_OBJ_SUN + i));
        // Behind BG colours 1-3: the hills hide the sun until it clears them.
        set_sprite_prop((u8)(OAM_SUN + i), OBJ_PAL_SUN | S_BANK | S_PRIORITY);
    }
    text_shown = 0;
    text_pending = TEXT_ROWS_ALL;
    text_service(4);
    if (kind == ENDING_HEXA_CODA) {
        sun_at(SUN_HIGH_Y);
        hexa_frame(0);
    } else {
        void_frame(0);
    }
}

u8 ending_step(u8 pressed) BANKED {
    u16 f;
    u8 beat;
    if ((pressed & J_START) && ending_frame >= ENDING_SKIP_GUARD) return 1;
    // The loop calls this right after its VBlank wait: palette RAM first,
    // while it is still writable.
    if (ramp_slot < ENDING_RAMP_SLOTS && in_vblank()) {
        ramp_load(ramp_shown, ramp_slot);
        ++ramp_slot;
        if (ramp_slot < ENDING_RAMP_SLOTS && in_vblank()) {
            ramp_load(ramp_shown, ramp_slot);
            ++ramp_slot;
        }
    }
    f = ++ending_frame;
    if (ending_kind == ENDING_HEXA_CODA) {
        if (f >= ENDING_HEXA_FRAMES) return 1;
        beat = (u8)(f >= 180);
    } else {
        if (f >= ENDING_VOID_FRAMES) return 1;
        beat = void_text_beat(f);
    }
    if (beat != text_shown) { text_shown = beat; text_pending = TEXT_ROWS_ALL; }
    text_service(1);
    if (ending_kind == ENDING_HEXA_CODA) {
        hexa_frame(f);
        return 0;
    }
    {
        u8 step = void_rift_target(f);
        if (step != rift_shown) rift_show(step);
    }
    {
        u8 step = void_ramp_target(f);
        if (step != ramp_shown) { ramp_shown = step; ramp_slot = 0; }
    }
    void_frame(f);
    return 0;
}

void ending_stop(void) BANKED {
    park_all();
    OBJ_HIDE();
    ending_frame = 0;
}

#pragma bank 38
// Death card (lane 14 design, plan §4): framed results with a big score,
// NEW BEST ribbon, the stage the hero fell in, one lore line, the easy
// hint, and the hero's REAL class sprite drawn 2x, slumped by a campfire
// and then looking up at a rising spark.
//
// VRAM: the font stays in bank 0 (console). Every hand-drawn tile (frame,
// digits, night panel, fire) lives in VRAM bank 1 from DS_BG_BASE, and the
// 2x hero plus spark/tear OBJ tiles live in OBJ bank 1 from 0. Nothing here
// reads palette RAM: every colour comes from ROM tables (WasmBoy and the
// MiSTer core do not return BCPD/OCPD reads).
//
// PARKED (#572): Carmelo kept main's reworked GAME OVER (#189, gameover.c),
// so this card is compiled out. Build with -DQUINTRA_DEATH_CARD and point
// gameover_enter/gameover_tick at death_screen_enter/death_screen_tick
// (and call death_record_now from room_start_death) to revive it.
#ifdef QUINTRA_DEATH_CARD

#include "render/solmar_art.h"
#include <gb/gb.h>
#include <gb/cgb.h>
#include <gbdk/console.h>
#include <gbdk/font.h>
#include <string.h>

#include "render/obj_band.h"
#include "audio/music.h"
#include "audio/sfx.h"
#include "core/types.h"
#include "game/death_screen.h"
#include "game/boss_rush.h"
#include "game/player.h"
#include "game/run_state.h"
#include "game/spawn_reach.h"
#include "game/sram.h"
#include "render/class_palettes.h"
#include "render/palette.h"
#include "render/text.h"
#include "render/tiles.h"
#include "content.h"

BANKREF(death_screen_enter)

#define DS_BG_BASE 0x40
#include "game/death_card_art.inc"
#include "game/death_skull_art.inc"

// Phase 0: the full-screen skull pops up from below (BG, bank-1 tiles).
// Phase 1: the results card.
#define DS_POP  0
#define DS_CARD 1
#define DS_POP_MIN   45     // frames before A/START may skip the skull
#define DS_POP_AUTO  210    // the skull hands over to the card by itself
#define DS_FILL_TILE DS_SKULL_TILES
#define DS_OBJ_POP_TEAR 0xFF   // solid colour-0 tile under the rise

// SCY per frame: rise from below with an ease-out, overshoot, settle.
static const u8 ds_rise[25] = {
    144, 160, 174, 187, 199, 209, 218, 225, 232, 237, 242, 246, 249,
    251, 253, 254, 255, 0, 4, 7, 8, 6, 3, 1, 0,
};
static const u8 ds_blank_tile[16];

// WRAM sits at the stack floor (#572): the screen-local phase, clock and
// hero-loop counter borrow the spawn flood's queue (SCRATCH_GAMEOVER, see
// spawn_reach.h). death_screen_enter() and ds_card_enter() set them before
// any read, and the death screen never builds a room or snaps a reward.
#define death_screen_phase (SCRATCH_GAMEOVER[0])

#define DS_OBJ_HERO   0     // 16 tiles: the 2x class sprite, 4x4
#define DS_OBJ_SPARK  16
#define DS_OBJ_TEAR   17
#define DS_SPR_SPARK  16
#define DS_SPR_TEAR   17

#define DS_ATTR_BANK1 0x08
#define DS_ATTR_XFLIP 0x20
#define DS_ATTR_YFLIP 0x40

#define PAL_TEXT   0
#define PAL_FRAME  1
#define PAL_GOLD   2
#define PAL_RIBBON 3
#define PAL_HINT   4
#define PAL_LORE   5
#define PAL_NIGHT  6
#define PAL_FIRE   7

#define DS_INPUT_MIN 40     // frames before A/START may leave the card
#define DS_LOOP      160    // hero loop length

// WRAM is at the stack floor: the death screen owns one byte. death_flags
// packs its booleans (low nibble) and the killing Colossus's stage + 1 (high
// nibble, 0 = none, so every death_flags = 0 also clears it; see
// death_screen.h). The rest borrows SCRATCH_GAMEOVER.
u8 death_flags;

#define ds_t    (SCRATCH_GAMEOVER[1])
#define ds_loop (SCRATCH_GAMEOVER[2])
#define DS_RELEASED  0x02   // keys came up since the phase began
#define DS_NEW_BEST  0x04   // sram_meta_record() bit 0
#define ds_class (player.class_id < 5 ? player.class_id : 0)
#define ds_hero_x 10
#define ds_hero_y 48

static const u16 ds_pals[8][4] = {
    // text: navy ground, white ink
    { BGR555( 2,  3,  9), BGR555( 8, 10, 18), BGR555(20, 22, 28), BGR555(31, 31, 31) },
    // frame: navy, dark gold, teal, bright gold
    { BGR555( 2,  3,  9), BGR555(16, 11,  2), BGR555( 6, 20, 18), BGR555(31, 25,  8) },
    // gold labels and score digits (colour 1 is the digit shadow)
    { BGR555( 2,  3,  9), BGR555( 9,  5,  2), BGR555(24, 16,  4), BGR555(31, 27, 10) },
    // NEW BEST ribbon: red band, white ink
    { BGR555(18,  3,  5), BGR555(24,  8,  8), BGR555(28, 16, 16), BGR555(31, 31, 31) },
    // hint: cyan ink
    { BGR555( 2,  3,  9), BGR555( 6, 12, 16), BGR555(10, 20, 24), BGR555(14, 28, 31) },
    // lore: violet ink
    { BGR555( 2,  3,  9), BGR555(10,  8, 16), BGR555(18, 14, 26), BGR555(25, 20, 31) },
    // night panel: sky, dim star, stone, bright star
    { BGR555( 1,  2,  6), BGR555(10, 12, 20), BGR555(11, 11, 15), BGR555(28, 28, 31) },
    // campfire on the night sky
    { BGR555( 1,  2,  6), BGR555(24,  6,  2), BGR555(31, 16,  2), BGR555(31, 29, 10) },
};

// Spark and tear share OBJ palette 2: colour 2 cyan-white, 3 white glint.
static const u16 ds_obj_fx[4] = {
    BGR555(0, 0, 0), BGR555(10, 18, 31), BGR555(18, 26, 31), BGR555(31, 31, 31),
};

static const char *const ds_lore_generic[4] = {
    "FIVE DEFY UNNAMING", "BELLS KEEP NAMES",
    "REKINDLE THE DAWN", "THE WILD REMEMBERS",
};
static const char *const ds_lore_stage[9] = {
    "CRYSTALS LISTEN", "THE ROOTS HUNGER", "THE KILN WAKES",
    "NOTHING THAWS HERE", "A DARK HEART BEATS", "THE GATE WATCHES",
    "THE SUN NEVER SETS", "THE MOON BLEEDS", "WHERE NAMES END",
};
// Falling to a Colossus (lane 14 Colossus copy, final lane 15 names).
static const char *const ds_lore_boss[9] = {
    "IT KNOWS YOUR NAME", "THE COIL CLOSES", "THE KILN KEEPS YOU",
    "HELD IN THE WEB", "THE MIRE SWALLOWS", "THE GATE CLOSES",
    "NOON NEVER ENDS", "THE TALLY GROWS", "UNNAMED NOT GONE",
};
static const char *const ds_lore_vow[5] = {
    "FANG GUARDS FLAME", "SCALE HOLDS STONE", "WING READS SHADOW",
    "FIN REMEMBERS TIDE", "STING DEFIES ROT",
};

static u8 ds_stage(void) {
    // Mirrors room.c's dungeon mapping (its helper is static there).
    u8 s = run_state.bosses_beaten;
    if (run_state_was_cleared_boss() && s) s--;
    return (s < N_STAGES) ? s : (u8)(s % N_STAGES);
}

void death_record_now(void) BANKED {
    if (death_flags & DEATH_RECORDED) return;
    death_flags = DEATH_RECORDED;
    // Boss Rush keeps its own records in SRAM bank 2 and must never touch
    // the campaign's suspend save or meta counts.
    if (rush_active) return;
    // Permadeath holds from the frame of the fall: a power-off during the
    // death beat used to resume the run and skip this record.
    sram_clear_run();
    if (sram_meta_record(run_state.score, 0, run_state.run_timer) & 1)
        death_flags |= DS_NEW_BEST;
    if (!run_state.world_mode && run_state_is_boss_room())
        death_flags |= (u8)((ds_stage() + 1) << 4);
}

static u8 ds_len(const char *s) {
    u8 n = 0;
    while (s[n]) n++;
    return n;
}

static void ds_attr(u8 x, u8 y, u8 w, u8 attr) {
    u8 row[20];
    memset(row, attr, w);
    VBK_REG = 1;
    set_bkg_tiles(x, y, w, 1, row);
    VBK_REG = 0;
}

static void ds_cell(u8 x, u8 y, u8 tile, u8 attr) {
    set_bkg_tiles(x, y, 1, 1, &tile);
    attr |= DS_ATTR_BANK1;
    VBK_REG = 1;
    set_bkg_tiles(x, y, 1, 1, &attr);
    VBK_REG = 0;
}

static void ds_hrail(u8 y, u8 x0, u8 x1) {
    u8 x;
    for (x = x0; x <= x1; ++x) ds_cell(x, y, DS_T_H, PAL_FRAME);
}

static void ds_text(u8 x, u8 y, const char *s, u8 pal) {
    gotoxy(x, y);
    text_write(s);
    ds_attr(x, y, ds_len(s), pal);
}

static void ds_center(u8 y, const char *s, u8 pal) {
    u8 n = ds_len(s);
    ds_text((u8)((20 - n) >> 1), y, s, pal);
}

static u8 ds_digits(u16 v) {
    u8 n = 1;
    while (v >= 10) { v /= 10; n++; }
    return n;
}

// Label at column 9, value right-aligned to column 18.
static void ds_stat(u8 y, const char *label, u16 v) {
    ds_text(9, y, label, PAL_GOLD);
    gotoxy((u8)(19 - ds_digits(v)), y);
    text_u16(v);
}

static void ds_frame(void) {
    u8 y;
    // Outer rails with gem corners.
    ds_cell(0, 0, DS_T_GEM, PAL_FRAME);
    ds_cell(19, 0, DS_T_GEM, PAL_FRAME);
    ds_cell(0, 17, DS_T_GEM, PAL_FRAME);
    ds_cell(19, 17, DS_T_GEM, PAL_FRAME);
    ds_hrail(0, 1, 18);
    ds_hrail(17, 1, 18);
    for (y = 1; y < 17; ++y) {
        ds_cell(0, y, DS_T_V, PAL_FRAME);
        ds_cell(19, y, DS_T_V, PAL_FRAME);
    }
    // Header divider (row 2), panel bottom (row 11), footer divider (14).
    ds_cell(0, 2, DS_T_TEE_RIGHT, PAL_FRAME);
    ds_cell(19, 2, DS_T_TEE_LEFT, PAL_FRAME);
    ds_hrail(2, 1, 18);
    ds_cell(8, 2, DS_T_TEE_DOWN, PAL_FRAME);
    ds_cell(0, 11, DS_T_TEE_RIGHT, PAL_FRAME);
    ds_cell(19, 11, DS_T_TEE_LEFT, PAL_FRAME);
    ds_hrail(11, 1, 18);
    ds_cell(8, 11, DS_T_TEE_UP, PAL_FRAME);
    for (y = 3; y < 11; ++y) ds_cell(8, y, DS_T_V, PAL_FRAME);
    ds_cell(0, 14, DS_T_TEE_RIGHT, PAL_FRAME);
    ds_cell(19, 14, DS_T_TEE_LEFT, PAL_FRAME);
    ds_hrail(14, 1, 18);
}

static void ds_fire(u8 frame) {
    ds_cell(6, 8, frame ? DS_T_FIRE_B_TOP : DS_T_FIRE_A_TOP, PAL_FIRE);
    ds_cell(6, 9, frame ? DS_T_FIRE_B_BOT : DS_T_FIRE_A_BOT, PAL_FIRE);
}

static void ds_panel(void) {
    u8 x, y;
    for (y = 3; y < 11; ++y)
        for (x = 1; x < 8; ++x) ds_cell(x, y, DS_T_BLANK, PAL_NIGHT);
    ds_cell(2, 3, DS_T_STAR, PAL_NIGHT);
    ds_cell(6, 4, DS_T_STAR, PAL_NIGHT);
    ds_cell(4, 3, DS_T_STAR, PAL_NIGHT | DS_ATTR_XFLIP);
    ds_cell(7, 6, DS_T_STAR, PAL_NIGHT | DS_ATTR_YFLIP);
    for (x = 1; x < 8; ++x) ds_cell(x, 10, DS_T_STONE, PAL_NIGHT);
    ds_fire(0);
}

static void ds_score(void) {
    u16 v = run_state.score;
    u8 d[5], i;
    for (i = 5; i; --i) { d[i - 1] = (u8)(v % 10); v /= 10; }
    ds_text(11, 3, "SCORE", PAL_GOLD);
    for (i = 0; i < 5; ++i) {
        ds_cell((u8)(11 + i), 4, (u8)DS_T_DIGIT_TOP(d[i]), PAL_GOLD);
        ds_cell((u8)(11 + i), 5, (u8)DS_T_DIGIT_BOT(d[i]), PAL_GOLD);
    }
    if (death_flags & DS_NEW_BEST) {
        ds_text(9, 6, " NEW BEST ", PAL_RIBBON);
    } else {
        ds_stat(6, "BEST", sram_meta_best());
    }
}

// 2x nearest-neighbour copy of the hero's real 16x16 class sprite (four
// 8x8 tiles already in OBJ VRAM bank 0) into 16 OBJ tiles in bank 1. LCD
// is off, so VRAM reads are safe.
static u8 ds_dbl(u8 nib) {
    u8 r = 0, i;
    for (i = 0; i < 4; ++i) {
        r <<= 2;
        if (nib & (u8)(8 >> i)) r |= 3;
    }
    return r;
}

static void ds_load_hero(void) {
    u8 src[64];
    u8 dst[16];
    u8 dx, dy, row;
    const u8 *vram = (const u8 *)(0x8000u
        + (u16)(SPR_CLASS_BASE + ds_class * SPR_CLASS_STRIDE) * 16u);
    VBK_REG = 0;
    memcpy(src, vram, 64);
    VBK_REG = 1;
    for (dy = 0; dy < 4; ++dy) {
        for (dx = 0; dx < 4; ++dx) {
            const u8 *s = src + (u16)(((dy >> 1) << 1) + (dx >> 1)) * 16u;
            u8 sy0 = (u8)((dy & 1) << 2);
            for (row = 0; row < 8; ++row) {
                u8 sr = (u8)(sy0 + (row >> 1));
                u8 lo = s[sr << 1], hi = s[(sr << 1) + 1];
                if (dx & 1) { lo &= 0x0F; hi &= 0x0F; }
                else        { lo >>= 4;   hi >>= 4; }
                dst[row << 1] = ds_dbl(lo);
                dst[(row << 1) + 1] = ds_dbl(hi);
            }
            set_sprite_data((u8)(DS_OBJ_HERO + (dy << 2) + dx), 1, dst);
        }
    }
    set_sprite_data(DS_OBJ_SPARK, 2, ds_obj_tiles);
    VBK_REG = 0;
}

static void ds_place_hero(u8 yoff) {
    u8 i;
    for (i = 0; i < 16; ++i)
        move_sprite(i, (u8)(ds_hero_x + ((i & 3) << 3) + 8),
                    (u8)(ds_hero_y + yoff + ((i >> 2) << 3) + 16));
}

static void ds_lore_line(void) {
    u16 runs = sram_meta_runs();
    const char *line;
    if (death_boss_stage < 9) line = ds_lore_boss[death_boss_stage];
    else switch ((u8)(runs % 3u)) {
        case 0:  line = ds_lore_generic[(u8)((runs / 3u) & 3)]; break;
        case 1:  line = run_state.world_mode ? "THE WILD REMEMBERS"
                     : ds_lore_stage[ds_stage()]; break;
        default: line = ds_lore_vow[ds_class]; break;
    }
    ds_center(13, line, PAL_LORE);
}

static void ds_card_enter(void) {
    u8 i;
    DISPLAY_OFF;
    HIDE_WIN;
    OBJ_HIDE();
    move_bkg(0, 0);
    VBK_REG = 0;
    for (i = 0; i < 40; ++i) move_sprite(i, 0, 0);
    for (i = 0; i < 8; ++i) palette_bg_load(i, ds_pals[i]);

    font_init();
    { font_t f = font_load(font_min); font_set(f); }
    cls();
    palette_bg_fill_attrs(PAL_TEXT);

    VBK_REG = 1;
    set_bkg_data(DS_BG_BASE, DS_BG_TOTAL, ds_bg_tiles);
    VBK_REG = 0;
    tiles_load_all_class_sprites();
    solmar_art_load();
    ds_load_hero();
    class_palette_load_obj(1, ds_class);
    palette_obj_load(2, ds_obj_fx);

    ds_frame();
    ds_text(1, 1, "THE SPARK RETURNS", PAL_TEXT);
    ds_panel();
    ds_score();
    ds_stat(7, "ROOMS", (u16)run_state.room_counter);
    ds_stat(8, "KILLS", run_state_enemies_killed_total());
    ds_text(9, 9, "TIME", PAL_GOLD);
    {
        u16 m = (u16)(run_state.run_timer / 60);
        gotoxy((u8)(16 - ds_digits(m)), 9);
        text_u16(m);
        text_write(":");
        text_digit((u8)((run_state.run_timer % 60) / 10));
        text_digit((u8)(run_state.run_timer % 10));
    }
    ds_stat(10, "RUNS", sram_meta_runs());
    ds_center(12, run_state.world_mode ? "RIFTWILD"
        : stage_names[ds_stage()], PAL_TEXT);
    ds_lore_line();
    ds_center(15, RUN_IS_EASY() ? "TRY ANOTHER HERO" : "PICK EASY AT HERO",
              PAL_HINT);
    ds_center(16, "PRESS START", PAL_TEXT);

    for (i = 0; i < 16; ++i) {
        set_sprite_tile(i, (u8)(DS_OBJ_HERO + i));
        set_sprite_prop(i, DS_ATTR_BANK1 | 1);
    }
    set_sprite_tile(DS_SPR_SPARK, DS_OBJ_SPARK);
    set_sprite_prop(DS_SPR_SPARK, DS_ATTR_BANK1 | 2);
    set_sprite_tile(DS_SPR_TEAR, DS_OBJ_TEAR);
    set_sprite_prop(DS_SPR_TEAR, DS_ATTR_BANK1 | 2);
    ds_place_hero(2);

    ds_t = 0;
    ds_loop = 0;
    death_flags &= (u8)~DS_RELEASED;
    death_screen_phase = DS_CARD;
    music_play_gameover();
    SHOW_BKG;
    SHOW_SPRITES;
    DISPLAY_ON;
}

// Slump and sniffle, look up, then watch a spark rise: sad but hopeful.
static void ds_animate(void) {
    u8 t = ds_loop;
    u8 yoff;
    if (t < 80) {
        yoff = (u8)(2 + ((t >> 4) & 1));
        if (t >= 16 && t < 64)
            move_sprite(DS_SPR_TEAR, (u8)(ds_hero_x + 22 + 8),
                        (u8)(ds_hero_y + yoff + 12 + ((t - 16) >> 2) + 16));
        else move_sprite(DS_SPR_TEAR, 0, 0);
    } else {
        yoff = (t < 100) ? 0 : (u8)((t >> 4) & 1);
        move_sprite(DS_SPR_TEAR, 0, 0);
    }
    ds_place_hero(yoff);
    if (t >= 80) {
        u8 rise = (u8)((t - 80) >> 1);
        u8 sx = (u8)(52 + (((t >> 3) & 1) ? 1 : 0));
        move_sprite(DS_SPR_SPARK, (u8)(sx + 8), (u8)(62 - rise + 16));
        if (t == 80) sfx_play(SFX_HEART);
    } else move_sprite(DS_SPR_SPARK, 0, 0);
    if ((ds_t & 7) == 0) ds_fire((u8)((ds_t >> 3) & 1));
    if ((ds_t & 31) == 0)
        ds_center(16, ((ds_t >> 5) & 1) ? "           " : "PRESS START",
                  PAL_TEXT);
    if (++ds_loop >= DS_LOOP) ds_loop = 0;
}

// The chibi skull: loaded whole with the LCD off, then risen into view by
// SCY alone (no tile or palette writes while the LCD is on).
void death_screen_enter(void) BANKED {
    u8 i, fill_attr;
    u8 row[20];
    death_record_now();   // no-op unless the fall skipped room_start_death

    DISPLAY_OFF;
    HIDE_WIN;
    OBJ_HIDE();
    VBK_REG = 0;
    for (i = 0; i < 40; ++i) move_sprite(i, 0, 0);
    for (i = 0; i < 7; ++i) palette_bg_load(i, ds_skull_pal + (u16)i * 4u);
    palette_obj_load(2, ds_obj_fx);
    VBK_REG = 1;
    set_bkg_data(0, DS_SKULL_TILES, ds_skull_tile_data);
    set_bkg_data(DS_FILL_TILE, 1, ds_blank_tile);
    // Tile 255: unused by the skull (0..DS_SKULL_TILES) in either BG
    // addressing mode, so the tear cannot overwrite a skull tile.
    set_sprite_data(DS_OBJ_POP_TEAR, 1, ds_obj_tiles + 16);
    set_bkg_tiles(0, 0, 20, 18, ds_skull_attr);
    // Rows 18-31 show beneath the skull while it rises.
    fill_attr = (u8)(ds_skull_attr[0] & 0x0F);
    memset(row, fill_attr, 20);
    for (i = 18; i < 32; ++i) set_bkg_tiles(0, i, 20, 1, row);
    VBK_REG = 0;
    set_bkg_tiles(0, 0, 20, 18, ds_skull_map);
    memset(row, DS_FILL_TILE, 20);
    for (i = 18; i < 32; ++i) set_bkg_tiles(0, i, 20, 1, row);
    set_sprite_tile(DS_SPR_TEAR, DS_OBJ_POP_TEAR);
    set_sprite_prop(DS_SPR_TEAR, DS_ATTR_BANK1 | 2);
    move_bkg(0, ds_rise[0]);

    death_screen_phase = DS_POP;
    ds_t = 0;
    death_flags &= (u8)~DS_RELEASED;
    SHOW_BKG;
    SHOW_SPRITES;
    DISPLAY_ON;
}

static u8 ds_pop_tick(u8 pressed) {
    u8 t = ds_t;
    if (t < sizeof(ds_rise)) {
        move_bkg(0, ds_rise[t]);
        if (t == 17) sfx_play(SFX_REFUSE);   // the sad little "nuh-uh"
    } else {
        // Settled: a soft jiggle every 32 frames, and a tear down the cheek.
        u8 k = (u8)(t & 31);
        move_bkg((k < 4) ? (u8)((k & 1) ? 1 : 255) : 0, 0);
        k = (u8)((t - sizeof(ds_rise)) & 63);
        if (k < 40)
            move_sprite(DS_SPR_TEAR, 106 + 8, (u8)(78 + (k >> 2) + 16));
        else move_sprite(DS_SPR_TEAR, 0, 0);
    }
    if (t >= DS_POP_AUTO) return 1;
    return (t >= DS_POP_MIN && (death_flags & DS_RELEASED) && (pressed & (J_START | J_A)))
        ? 1 : 0;
}

screen_id_t death_screen_tick(u8 keys, u8 pressed) BANKED {
    if (!keys) death_flags |= DS_RELEASED;
    if (ds_t < 255) ds_t++;
    if (death_screen_phase == DS_POP) {
        if (ds_pop_tick(pressed)) {
            move_sprite(DS_SPR_TEAR, 0, 0);
            ds_card_enter();
        }
        return SCREEN_SELF;
    }
    ds_animate();
    // A held or mashed A/START from the fatal fight cannot skip the card:
    // a press counts only after a short minimum and a full release.
    if (ds_t >= DS_INPUT_MIN && (death_flags & DS_RELEASED)
        && (pressed & (J_START | J_A))) {
        death_flags = 0;   // also clears the boss stage nibble
        return SCREEN_TITLE;
    }
    return SCREEN_SELF;
}

#endif  // QUINTRA_DEATH_CARD

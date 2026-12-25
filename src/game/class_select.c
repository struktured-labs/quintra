#pragma bank 44
// #1166: bank 44, out of the hot combat/projectile bank 3 (a menu screen;
// the screen table reaches it through BANK(class_select_enter)).
// CLASS_SELECT — pick a class for this run.
// Five-vessel class selection with live generated loadout previews.

#include "game/solmar.h"
#include "render/solmar_art.h"
#include <gb/gb.h>
#include <gb/cgb.h>

#include "audio/sfx.h"
#include "core/types.h"
#include "game/class_select.h"
#include "game/loop.h"
#include "game/player.h"
#include "game/sram.h"
#include "render/class_palettes.h"
#include "render/crown_tiles.h"
#include "render/lcd_veil.h"
#include "render/palette.h"
#include "render/tiles.h"
#include "content.h"

BANKREF(class_select_enter)

u8 class_select_cursor;
u8 class_select_easy_mode;
u8 class_select_pal_steps;
u8 class_select_vbl_work;
u8 class_select_hero_wins[CROWN_SLOTS];
u8 class_select_hero_tier[CROWN_SLOTS];

static const u16 cs_palette[4] = {
    BGR555( 0,  2,  6),    // 0: deep blue
    BGR555( 4,  8, 18),    // 1: frame, inner line
    BGR555(10, 18, 31),    // 2: frame, outer line
    BGR555(30, 30, 31),    // 3: white
};

static const u16 gold_palette[4] = {
    BGR555( 0,  2,  6),
    BGR555(12,  8,  2),
    BGR555(22, 16,  4),
    BGR555(31, 25,  6),
};

// Dim prompt/hint text: cs_palette color 2 promoted to font foreground.
static const u16 lavender_palette[4] = {
    BGR555( 0,  2,  6),
    BGR555( 4,  8, 18),    // the list frame's lines, as cs_palette
    BGR555(10, 18, 31),
    BGR555(20, 16, 28),
};

// Jeweled Normal crown: gold metal plus a ruby on color 3.
static const u16 royal_palette[4] = {
    BGR555( 0,  2,  6),
    BGR555(12,  8,  2),
    BGR555(31, 25,  6),
    BGR555(31,  6,  8),
};

static void cache_copy(u8 slot, const u16 *colors) {
    u8 i;
    for (i = 0; i < 4; ++i) bg_pal_cache[slot][i] = colors[i];
}

// Fill the VBlank caches and arm a rotating multi-frame commit. Accent
// colors 1..3 come from the already-banked class OBJ table via WRAM.
static void cache_and_arm_palettes(void) {
    u8 slot;
    class_palette_cache_obj(1, class_select_cursor);
    cache_copy(CS_PAL_BODY, cs_palette);
    cache_copy(CS_PAL_GOLD, gold_palette);
    bg_pal_cache[CS_PAL_ACCENT][0] = cs_palette[0];
    bg_pal_cache[CS_PAL_ACCENT][1] = obj_pal_cache[1][1];
    bg_pal_cache[CS_PAL_ACCENT][2] = obj_pal_cache[1][2];
    bg_pal_cache[CS_PAL_ACCENT][3] = obj_pal_cache[1][3];
    cache_copy(CS_PAL_LAVENDER, lavender_palette);
    cache_copy(CS_PAL_ROYAL, royal_palette);

    // The stat panel, the kit panel in the hero's colour, and the stat
    // icons' OBJ slots; with the crowns' that is every slot but the hero's.
    class_select_page_palettes();
    class_select_arm_crown_pals();

    // Four half-bursts (BG lo/hi, OBJ lo/hi) per rotating pass.
    class_select_pal_steps = (u8)(PALETTE_OBJ_COMMIT_PASSES * 4);
    // Class select owns BG palettes via bg_pal_cache bursts from here on.
    palette_bg_dirty = 0;
    palette_bg_pending_commit = 0;
    class_select_vbl_work = 1;
}

// Live 16x16 preview of the highlighted class, in its own colors.
static void update_preview(void) {
    u8 base = (u8)(SPR_CLASS_BASE + (u8)(class_select_cursor * SPR_CLASS_STRIDE));
    u8 sx = 132, sy = 32;             // over the stats
    if (class_select_cursor == SOLMAR_CURSOR) base = SOLMAR_PREVIEW_TILE;
    set_sprite_tile(0, base);
    set_sprite_tile(1, (u8)(base + 1));
    set_sprite_tile(2, (u8)(base + 2));
    set_sprite_tile(3, (u8)(base + 3));
    set_sprite_prop(0, 0x01); set_sprite_prop(1, 0x01);
    set_sprite_prop(2, 0x01); set_sprite_prop(3, 0x01);
    move_sprite(0, sx,         sy);
    move_sprite(1, (u8)(sx+8), sy);
    move_sprite(2, sx,         (u8)(sy+8));
    move_sprite(3, (u8)(sx+8), (u8)(sy+8));
    // Crown follows the preview origin so a later idle bob carries it.
    class_select_place_head_crown(sx, sy);
}

// A redraw ends where it always has, early in its fourth frame.
// loop_frame_counter at A seeds the run, so a quicker page would move every
// seed a headless test boots.
#define REDRAW_VBLANKS 3u
#define REDRAW_LY     40u

static void refresh(void) {
    u8 from = loop_pass_vbl;
    class_select_page_draw();
    update_preview();
    cache_and_arm_palettes();
    while ((u8)(g_vbl_epoch - from) < REDRAW_VBLANKS) ;
    while ((u8)(LY_REG - REDRAW_LY) >= 100u) ;
}

// Entry's VBlanks, for the same reason as REDRAW_VBLANKS.
#define ENTER_VBLANKS 11u

void class_select_enter(void) {
    u8 slot;
    u8 from = loop_pass_vbl;
    // Behind the palette veil (#1029): font_init() and font_load() turn the
    // LCD on and off by themselves, so the page used to flash white and then
    // draw itself in the title's colours.
    lcd_veil_up();
    VBK_REG = 0;
    lcd_veil_font_min();

    // Class metasprites for the live preview
    tiles_load_all_class_sprites();

    class_select_cursor = 0;
    class_select_easy_mode = 0;
    class_select_load_crowns();
    solmar_cs_enter();
    class_select_page_dress();
    class_select_page_draw();
    update_preview();
    cache_and_arm_palettes();
    // The first frame in full colour; the rotating commit still follows, for
    // cores that drop writes in one burst.
    for (slot = 0; slot < 8; ++slot) {
        palette_bg_load(slot, bg_pal_cache[slot]);
        palette_obj_load(slot, obj_pal_cache[slot]);
    }
    while ((u8)(g_vbl_epoch - from) < ENTER_VBLANKS) ;
    lcd_veil_down_sprites();
    palette_bg_dirty = 0;
    palette_bg_pending_commit = 0;
    SHOW_BKG;
}

void class_select_exit(void) {
    // Park preview + cursor sprites and stop palette bursts so the next
    // screen's palettes are not overwritten mid-VBlank.
    u8 i;
    for (i = 0; i < 10; ++i) move_sprite(i, 0, 0);
    class_select_pal_steps = 0;
    class_select_vbl_work = 0;
}

screen_id_t class_select_tick(u8 keys, u8 pressed) {
    // Queued palette VBlank work. loop_run calls this tick right after
    // input_poll(), still at the top of the blank. Skip on A/B: that frame
    // leaves the screen (and A seeds the run) exactly like main.
    if (class_select_vbl_work && !(pressed & (J_A | J_B)))
        class_select_vblank_step();
    {
        u8 r = solmar_cs_input(keys, pressed);
        if (r == SOLMAR_CS_START) return SCREEN_RUN_INIT;
        if (r == SOLMAR_CS_REDRAW) refresh();
        if (r) return SCREEN_SELF;
    }
    if (pressed & J_UP) {
        if (class_select_cursor == 0)
            class_select_cursor = (u8)(N_CLASSES - 1);
        else
            class_select_cursor--;
        refresh();
        sfx_play_cue(SFX_CUE_CURSOR);          // soft move blip
    } else if (pressed & J_DOWN) {
        class_select_cursor++;
        if (class_select_cursor >= N_CLASSES) class_select_cursor = 0;
        refresh();
        sfx_play_cue(SFX_CUE_CURSOR);
    }

    if (pressed & J_SELECT) {
        class_select_easy_mode = class_select_easy_mode ? 0 : 1;
        refresh();
        sfx_play_cue(SFX_CUE_CURSOR);
    }

    if (pressed & J_A) {
        sfx_play_cue(SFX_CUE_CONFIRM);         // confirm
        player_init_from_class(class_select_cursor);
        return SCREEN_RUN_INIT;
    }
    if (pressed & J_B) {
        sfx_play_cue(SFX_CUE_CANCEL);         // cancel
        return SCREEN_TITLE;
    }
    return SCREEN_SELF;
}

void class_select_draw(void) {
    // No per-frame redraw; refresh() runs on a change only.
}

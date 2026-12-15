#pragma bank 40
// LCD-on blanking for room rebuilds (#1029). Closing a dialog page, a door
// without a slide, a Riftwild portal and the end of every slide rebuilt the
// room with the LCD off. On CGB an LCD-off screen is white: 17-28 frames
// after each dialog page and 73 on one portal, a white strobe between
// wayfarer pages.
//
// The veil keeps the LCD on and makes the screen black instead: all eight
// BG palettes are written black (the HUD window shares them) and sprites
// go off. The rebuild then runs behind it. Its VRAM writes all go through
// GBDK's STAT-waiting copiers (set_bkg_data/tiles, set_tiles, vmemcpy) or
// the cart's own STAT-waiting loops, which are safe with the LCD on (the
// #511 CONTINUE curtain relied on that for procgen; the veil replaces it
// and covers every room_enter). Palette loads
// made under the veil only update palette.c's BG shadow (OBJ loads still go
// through, sprites being off). lcd_veil_down writes every BG slot and the
// OBJ slots loaded meanwhile, each byte once STAT
// leaves mode 2/3, with interrupts held so the band ISR cannot push a write
// into mode 3.
//
// LCD-off rebuilds raised no VBlank interrupts, so the run clock and the
// audio sequencer stood still. VBlanks under the veil are load time too:
// lcd_veil_down puts the run clock back and lets audio skip them.

#include <gb/gb.h>
#include <gb/cgb.h>

#include "game/loop.h"
#include "render/lcd_veil.h"
#include "render/obj_band.h"
#include "render/palette.h"

extern u8 audio_vbl_epoch;

static u8 veil_ticks;
static u8 veil_sprites;

// Whether sprites are on, counting the HUD band's own cut as on. From line
// 135 to the VBlank the band ISR holds OBJ off (LYC = OBJ_BAND_CUT_LYC marks
// it) and VBlank turns it back on. A veil raised inside that window read
// LCDC alone, saw sprites off and, once OBJ_HIDE had cleared the mark, never
// showed them again: a Riftwild portal (den or cave stair) whose rebuild
// happened to end there left the hero and every sprite invisible until the
// next cardinal transition. Interrupts are held so the cut cannot land
// between the two reads.
static u8 obj_shown(void) {
    u8 on;
    __critical {
        on = (u8)(LCDC_REG & LCDCF_OBJON);
        if (LYC_REG == OBJ_BAND_CUT_LYC) on = LCDCF_OBJON;
    }
    return on;
}

// One 4-colour slot, each byte written once STAT reads mode 0 or 1. With
// the LCD off STAT reads mode 0, so the wait falls straight through.
static void veil_write(u8 obj, u8 slot, const u8 *src) {
    u8 n = 8;
    u8 index = (u8)(0x80 | (slot << 3));
    if (obj) rOCPS = index; else rBCPS = index;
    do {
        u8 b = src ? *src++ : 0;
        __critical {
            while (STAT_REG & STATF_BUSY)
                ;
            if (obj) rOCPD = b; else rBCPD = b;
        }
    } while (--n);
}

void lcd_veil_up(void) BANKED {
    u8 slot;
    if (palette_veil) return;
    veil_ticks = g_vbl_ticks;
    veil_sprites = obj_shown();
    OBJ_HIDE();
    if (LCDC_REG & LCDCF_ON) wait_vbl_done();
    palette_veil = 1;
    palette_obj_veil_dirty = 0;
    // A pending heal would write room colours back over the black.
    palette_bg_pending_commit = 0;
    palette_bg_dirty = 0;
    // Black all 64 BG palette bytes in one burst at the top of VBlank,
    // so no drawn frame shows half the room's colours. Late (or with the
    // LCD off) fall back to the per-byte STAT-waiting writer.
    if ((u8)(LY_REG - 144u) < 4u) {
        u8 n = 64;
        rBCPS = 0x80;
        do { rBCPD = 0; } while (--n);
    } else {
        for (slot = 0; slot < 8; ++slot) veil_write(0, slot, 0);
    }
    DISPLAY_ON;
}

void lcd_veil_down(void) BANKED {
    u8 slot, mask, sprites;
    if (palette_veil) {
        // Rebuilds end with SHOW_SPRITES; keep them off until the colours
        // they sit on are back.
        sprites = (u8)(veil_sprites | obj_shown());
        OBJ_HIDE();
        if (LCDC_REG & LCDCF_ON) wait_vbl_done();
        // Same burst as lcd_veil_up, so the room appears in one frame.
        if ((u8)(LY_REG - 144u) < 3u) {
            const u8 *src = (const u8 *)palette_bg_shadow;
            u8 n = 64;
            rBCPS = 0x80;
            do { rBCPD = *src++; } while (--n);
        } else {
            for (slot = 0; slot < 8; ++slot)
                veil_write(0, slot, (const u8 *)palette_bg_shadow[slot]);
        }
        mask = palette_obj_veil_dirty;
        for (slot = 0; slot < 8; ++slot, mask >>= 1)
            if (mask & 1)
                veil_write(1, slot, (const u8 *)palette_obj_shadow[slot]);
        palette_veil = 0;
        palette_obj_veil_dirty = 0;
        g_vbl_ticks = veil_ticks;
        audio_vbl_epoch = g_vbl_epoch;
        if (sprites) SHOW_SPRITES;
    }
    DISPLAY_ON;
}

void lcd_veil_down_sprites(void) BANKED {
    // A SHOW_SPRITES placed before lcd_veil_down could land mid-frame and
    // draw sprite rows over the black veil until lcd_veil_down hid them.
    if (palette_veil) veil_sprites = LCDCF_OBJON;
    else SHOW_SPRITES;
    lcd_veil_down();
}

// font_init(); font_set(font_load(font_min)); with the LCD kept on (#1040).
// GBDK switches the LCD off twice here: font_init's .tmode (only while the
// LCD is on: display_off, then .remove_LCD, which this cart stubs) and
// font_load's leading call. Everything else is replayed from GBDK's own
// code: .tmode_out (a STAT-waiting clear of 0x9800, text mode on), .tmode's
// LCDC tail, font_init after its `push bc; call .tmode`, and font_load
// after its `call display_off`. .tmode's di/ei are left out: around a
// STAT-paced clear with the LCD on they would mask the VBlank for frames.
// test_lcd_on_transitions pins the GBDK bytes this relies on.
void lcd_veil_font_min(void) BANKED __naked {
    __asm
    call .tmode_out
    ld hl, #0xFF40
    ld a, (hl)
    or a, #0x81
    and a, #0xE7
    ld (hl), a
    ld hl, #1$
    push hl
    push bc
    jp _font_init+4
1$:
    ld hl, #_font_min
    call font_load+3
    ret
    __endasm;
}

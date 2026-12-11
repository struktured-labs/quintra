#include <gb/gb.h>

#include "render/text.h"
#include "core/rng.h"
#include "input/input.h"
#include "audio/audio.h"
#include "game/boss_rush.h"
#include "game/loop.h"
#include "game/title.h"
#include "game/class_select.h"
#include "game/run_init.h"
#include "game/room.h"
#include "game/gameover.h"
#include "game/victory.h"
#include "game/inventory.h"
#include "game/map.h"
#include "game/dialog.h"
#include "game/vignette.h"
#include "game/attract.h"
#include "render/palette.h"
#include "render/obj_band.h"

/* Bare decls: do not include enemy_new_ai.h (pulls entity.h into HOME). */
extern u8 leybeam_flush_pending;
extern u8 new_monsters_in_room;
void leybeam_vblank_flush(void) BANKED;
void loop_overrun_vblank_flush(void) BANKED;


screen_id_t loop_current_screen = SCREEN_BOOT;
u16         loop_frame_counter  = 0;

// True-60Hz tick source (see loop.h). ISRs must live in home and stay
// tiny: one increment.
volatile u8 g_vbl_ticks = 0;
// Monotonic hardware-audio clock. Unlike g_vbl_ticks, room_tick never drains
// this byte; audio_tick takes an unsigned delta from its own last observation.
// That keeps tempo at 59.7 Hz even when a dense simulation spans two VBlanks.
volatile u8 g_vbl_epoch = 0;
u8 loop_pass_vbl;
static void loop_vbl_isr(void) NONBANKED {
    g_vbl_ticks++;
    g_vbl_epoch++;
    // Undo only the HUD band's own OBJ cut (#760; LYC marks it).
    if (LYC_REG == OBJ_BAND_CUT_LYC) {
        LYC_REG = OBJ_BAND_LYC;
        LCDC_REG |= LCDCF_OBJON;
    }
}

// Sprites stay off the bottom HUD row (#760; render/obj_band.h). OBJ must be
// off before line 136 reaches mode 3, and the GBDK STAT dispatcher is too
// slow to get there from an LY = 136 interrupt, so this fires one line early
// and spins into line 136. The write lands about 50 dots into line 136's
// 80-dot mode 2 in double speed (cpu_fast() runs before loop_init); single
// speed would miss it. Interrupted VRAM/palette writes are safe either way:
// the dispatcher waits for HBlank before its reti.
// Screens without the bottom HUD (WY != 136 or no window) return at once.

void obj_band_hide(void) NONBANKED {
    __critical {
        LYC_REG = OBJ_BAND_LYC;          // no cut pending
        LCDC_REG &= (u8)~LCDCF_OBJON;   // HIDE_SPRITES
    }
}

static void obj_band_isr(void) NONBANKED {
    if (WY_REG != OBJ_BAND_Y
        || (LCDC_REG & (LCDCF_WINON | LCDCF_OBJON)) != (LCDCF_WINON | LCDCF_OBJON))
        return;
    while (LY_REG == (u8)(OBJ_BAND_Y - 1u))
        ;
    // Only cut inside the band itself. Served late (interrupts held off into
    // VBlank or past line 153), or with the LCD already off (LY reads 0), a
    // cut would miss this frame's VBlank restore and blank the next one.
    if ((u8)(LY_REG - OBJ_BAND_Y) >= 8u) return;
    LCDC_REG &= (u8)~LCDCF_OBJON;
    LYC_REG = OBJ_BAND_CUT_LYC;
}

// Bank references for the banked screen files (each defines a matching
// BANKREF(); bankpack patches these to the real assigned bank numbers).
BANKREF_EXTERN(title_enter)
BANKREF_EXTERN(class_select_enter)
BANKREF_EXTERN(run_init_enter)
BANKREF_EXTERN(room_enter)
BANKREF_EXTERN(inventory_enter)
BANKREF_EXTERN(map_enter)
BANKREF_EXTERN(dialog_enter)
BANKREF_EXTERN(gameover_enter)
BANKREF_EXTERN(victory_enter)
BANKREF_EXTERN(vignette_enter)
BANKREF_EXTERN(intro_enter)
BANKREF_EXTERN(rush_enter)

// The screen table. Each screen lives in its own translation unit; banked
// screens carry their BANK(fn) so the dispatcher can map them first.
const screen_t screens[SCREEN_COUNT] = {
    [SCREEN_BOOT]         = { 0, 0, 0, 0, 0 },
    [SCREEN_TITLE]        = { BANK(title_enter), title_enter,   title_exit,   title_tick,   title_draw   },
    [SCREEN_CLASS_SELECT] = { BANK(class_select_enter), class_select_enter, class_select_exit, class_select_tick, class_select_draw },
    [SCREEN_RUN_INIT]     = { BANK(run_init_enter), run_init_enter, run_init_exit, run_init_tick, run_init_draw },
    [SCREEN_INTRO]        = { BANK(intro_enter), intro_enter, intro_exit, intro_tick, 0 },
    [SCREEN_ROOM]         = { BANK(room_enter), room_enter,         room_exit,         room_tick,         room_draw         },
    [SCREEN_VIGNETTE]     = { BANK(vignette_enter), vignette_enter, 0, vignette_tick, 0 },
    [SCREEN_BOSS]         = { BANK(rush_enter), rush_enter, rush_exit, rush_tick, rush_draw },
    [SCREEN_MAP]          = { BANK(map_enter), map_enter, map_exit, map_tick, map_draw },
    [SCREEN_INVENTORY]    = { BANK(inventory_enter), inventory_enter, inventory_exit, inventory_tick, inventory_draw },
    [SCREEN_DIALOG]       = { BANK(dialog_enter), dialog_enter, dialog_exit, dialog_tick, dialog_draw },
    [SCREEN_GAMEOVER]     = { BANK(gameover_enter), gameover_enter, gameover_exit, gameover_tick, gameover_draw },
    [SCREEN_VICTORY]      = { BANK(victory_enter), victory_enter,  victory_exit,  victory_tick,  victory_draw  },
};

// Map a screen's bank before touching its function pointers (bank 0 =
// screen code is home / always mapped, leave the window alone).
static void screen_map(screen_id_t s) {
    if (screens[s].bank) SWITCH_ROM(screens[s].bank);
}

void loop_init(screen_id_t start) {
    loop_current_screen = start;
    loop_frame_counter  = 0;
    CRITICAL {
        add_VBL(loop_vbl_isr);
        add_LCD(obj_band_isr);
        LYC_REG = OBJ_BAND_LYC;
        STAT_REG = STATF_LYC;
    }
    set_interrupts(VBL_IFLAG | LCD_IFLAG);
    screen_map(start);
    if (screens[start].enter) screens[start].enter();
}

// Exit the current screen and enter `next`. Home-only: it maps other banks.
// input_poll() also calls it when an attract demo hands back to the title.
void loop_switch(screen_id_t next) {
    screen_id_t cur = loop_current_screen;
    screen_map(cur);
    if (screens[cur].exit) screens[cur].exit();
    loop_current_screen = next;
    // The next screen may reload the tiles the punctuation marks borrow.
    text_glyph_have = 0;
    screen_map(next);
    if (screens[next].enter) screens[next].enter();
}

void loop_run(void) {
    screen_id_t cur;
    screen_id_t next;

    for (;;) {
        // Record the VBlank epoch at the start of the iteration.
        loop_pass_vbl = g_vbl_epoch;
        input_poll();
        cur = loop_current_screen;

        screen_map(cur);
        if (screens[cur].tick) {
            next = screens[cur].tick(input_keys, input_pressed);
            if (next != SCREEN_SELF && next != cur) {
                loop_switch(next);
                cur = next;
            }
        }

        if (screens[cur].draw) { screen_map(cur); screens[cur].draw(); }

        audio_tick();

        // If this iteration already crossed VBlank, skip a second wait so
        // a tiny overrun stays at 60 Hz. Pending palette heals / Leybeam
        // stamps still land in LY 144-149 via a banked helper so this
        // home path stays as tight as the pre-specialist loop.
        if (g_vbl_epoch == loop_pass_vbl) {
            wait_vbl_done();
            // OBJ first: the title commit needs the top VBlank lines.
            if (palette_obj_pending_commit) palette_obj_commit_vblank();
            else if (palette_bg_pending_commit) palette_bg_commit_vblank();
            if (new_monsters_in_room && leybeam_flush_pending)
                leybeam_vblank_flush();
        } else if (palette_obj_pending_commit
                   || palette_bg_pending_commit
                   || (new_monsters_in_room && leybeam_flush_pending)) {
            loop_overrun_vblank_flush();
        }

        loop_frame_counter++;
        // Mix a bit of the frame counter into the RNG state for entropy
        if ((loop_frame_counter & 0x3FFF) == 0) rng_next();
    }
}

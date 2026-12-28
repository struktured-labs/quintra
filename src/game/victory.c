#pragma bank 17
// VICTORY — boss-defeated screen, returns to TITLE.
// Bank 17 (#1075): a cold screen, moved out of bank 3 so the hot combat
// and projectile code there has room.

#include <gb/gb.h>
#include <gb/cgb.h>
#include <gbdk/console.h>
#include <gbdk/font.h>

#include "render/obj_band.h"
#include "audio/music.h"
#include "core/types.h"
#include "game/spawn_reach.h"
#include "game/companion.h"
#include "game/ending.h"
#include "game/credits.h"
#include "game/player.h"
#include "game/run_state.h"
#include "game/sram.h"
#include "game/victory.h"
#include "render/lcd_veil.h"
#include "render/palette.h"
#include "render/text.h"

BANKREF(victory_enter)

// 0 = Void Lord ending playing, 4 = Hexa coda playing, 3 = results page.
u8 victory_ending_beat;
// Screen-only state borrows the room-build flood queue (spawn_reach.h):
// victory_enter rebuilds it, and the screen builds no room.
#define pulse         (SCRATCH_VICTORY[0])

static u8 dragmar_ready(void) {
    return (run_state.bosses_beaten == BOSSES_TO_WIN
        // Any Stage Reaper this run (#327). The per-dungeon bit still
        // counts for suspends saved before the run-long bit existed.
        && ((run_state.powerup_shrines & RUN_REAPER_RUN_BIT)
            || (run_state.dungeon_puzzles & RUN_REAPER_CLEARED_BIT))
        && !(run_state.dungeon_puzzles & RUN_HEXA_SANCTUM_BIT)
        && companion_discovered()) ? 1 : 0;
}

static const u16 victory_palette[4] = {
    BGR555( 0,  4,  2),    // 0: deep emerald
    BGR555( 4, 16,  6),    // 1: forest green
    BGR555(24, 28,  6),    // 2: bright yellow-green
    BGR555(31, 31, 24),    // 3: cream-gold
};

static u8 new_best;

static void render_results(void) {
    cls();
    gotoxy(6, 2);  text_write("VICTORY!");
    gotoxy(2, 5);  text_write("9 depths freed");
    gotoxy(2, 8);  text_write("rooms   "); text_u16((u16)run_state.room_counter);
    gotoxy(2, 9);  text_write("kills   "); text_u16(run_state_enemies_killed_total());
    gotoxy(2, 10); text_write("score   "); text_u16((u16)run_state.score);
    if (new_best & 1) text_write(" NEW!");
    gotoxy(2, 11); text_write("best    "); text_u16(sram_meta_best());
    gotoxy(2, 12); text_write("time    "); text_u16((u16)(run_state.run_timer / 60));
    text_write(":"); text_digit((u8)((run_state.run_timer % 60) / 10));
    text_digit((u8)(run_state.run_timer % 10));
    // Provisional (Carmelo, #1926): such a win counts, and sets no best time.
    if (run_state.warp.solved & WARP_USED_AHEAD) text_write(" BY RIFT");
    if (new_best & 2) text_write(" FAST!");
    gotoxy(0, 15);
    text_write(dragmar_ready() ? "START=END A=DRAGMAR" : "START=END A=DESCEND");
}

static u8 ending_gate_flags(void) {
    u8 flags = 0;
    if (dragmar_ready()) flags |= ENDING_DRAGMAR_READY;
    if (companion_discovered()) flags |= ENDING_HAS_ECHO;
    // The same reaper test as dragmar_ready (#327): any Stage Reaper this run.
    if ((run_state.powerup_shrines & RUN_REAPER_RUN_BIT)
            || (run_state.dungeon_puzzles & RUN_REAPER_CLEARED_BIT))
        flags |= ENDING_HAS_REAPER;
    return flags;
}

// The animated ending has finished (or START skipped it): settle on results.
static void show_results(void) {
    ending_stop();
    victory_ending_beat = 3;
    DISPLAY_OFF;
    VBK_REG = 0;
    palette_bg_load(0, victory_palette);
    palette_bg_load(7, victory_palette);
    render_results();
    // The ending painted its own attribute map (sky bands, hills, ground);
    // results text uses palette 0 everywhere, as before the ending existed.
    palette_bg_fill_attrs(0);
    SHOW_BKG;
    DISPLAY_ON;
}

void victory_enter(void) {
    u8 hexa_clear;
    sram_clear_run();   // run over -> suspend save dies with it
    // Record a WIN only on the true 9th boss. Endless-descent bosses
    // (10th, 11th, ...) reopen this screen but shouldn't inflate the
    // runs/wins counters — best score still updates via later deaths.
    new_best = 0;
    {
        hexa_clear = ((run_state.dungeon_puzzles & RUN_HEXA_SANCTUM_BIT)
            && run_state.bosses_beaten == (u8)(BOSSES_TO_WIN + 1)) ? 1 : 0;
        if (run_state.bosses_beaten == BOSSES_TO_WIN) {
            new_best = sram_meta_record(run_state.score, 1,
                (run_state.warp.solved & WARP_USED_AHEAD) ? 0xFFFFu : run_state.run_timer);
            // Solmar's win is his own crown (#1302), not his attack hero's.
            sram_meta_record_hero_win(
                PLAYER_IS_SOLMAR ? SOLMAR_TROPHY : player.class_id,
                run_state.difficulty);
        } else if (hexa_clear) {
            // The sixth colossus is a badge and a score, not another win.
            new_best = sram_meta_note_hexa(run_state.score);
            run_state.dungeon_puzzles &= (u8)~RUN_HEXA_SANCTUM_BIT;
        }
    }
    // Behind the palette veil, not DISPLAY_OFF: font_init() turned the LCD
    // back on, and a CGB dropped part of the ending's night sky and heroes'
    // colours, written while it drew (#1713).
    OBJ_HIDE();
    lcd_veil_up();
    VBK_REG = 0;
    HIDE_WIN;
    palette_bg_load(0, victory_palette);
    palette_bg_load(7, victory_palette);
    lcd_veil_font_min();        // clears the tile map too

    // The founding epilogue belongs to the canonical ninth-boss clear. Later
    // optional endless-descent colossi go straight to their results page.
    victory_ending_beat = hexa_clear ? 4
        : (run_state.bosses_beaten == BOSSES_TO_WIN) ? 0 : 3;
    pulse = 0;
    if (victory_ending_beat == 3) render_results();
    // Console glyph writes touch tile ids only. The colossus arenas (Hexa
    // Dragmar's sanctum above all) leave bank-1 attribute bytes that select
    // VRAM bank 1 and the carapace palettes, which painted the old body over
    // the results and hid most label glyphs. Reset every visible cell to the
    // victory palette in VRAM bank 0, as GAME OVER already does.
    palette_bg_fill_attrs(0);
    // The animated ending (#326) draws over that clean screen with its own
    // tiles, attributes and palettes; show_results() restores all three.
    if (victory_ending_beat != 3)
        ending_start(victory_ending_beat == 4 ? ENDING_HEXA_CODA : ENDING_VOID_LORD,
                     ending_gate_flags());
    music_play_victory();
    SHOW_BKG;
    if (victory_ending_beat != 3) lcd_veil_down_sprites();
    else lcd_veil_down();
}

void victory_exit(void) {}

screen_id_t victory_tick(u8 keys, u8 pressed) {
    if (victory_ending_beat == VICTORY_BEAT_CREDITS) {
        // #1277: the roll, then the results page.
        if (credits_step(keys, pressed)) { credits_stop(); show_results(); }
        return SCREEN_SELF;
    }
    if (victory_ending_beat != 3) {
        // START skips (after a short guard); A waits for the credits.
        if (ending_step(pressed)) {
            credits_start();
            victory_ending_beat = VICTORY_BEAT_CREDITS;
        }
        return SCREEN_SELF;
    }
    if (pressed & J_START) return SCREEN_TITLE;
    // Endless descent keeps the run but resumes in Riftwild. Explicit stage
    // topology clamps boss identity at stage nine, so regenerating room 220
    // would simply rebuild the sealed Void arena and trap the champion.
    // A qualified Void Lord clear offers Hexa Dragmar from this same page.
    if ((pressed & J_A) && victory_ending_beat == 3) {
        run_state.victory = 0;
        if (dragmar_ready()) {
            run_state.pending_unseal = 0;
            run_state.dungeon_puzzles |= RUN_HEXA_SANCTUM_BIT;
            return SCREEN_ROOM;
        }
        run_state_begin_world();
        return SCREEN_ROOM;
    }
    return SCREEN_SELF;
}

void victory_draw(void) {
    // The ending owns every palette while it plays.
    if (victory_ending_beat != 3) return;
    // Pulse color index 2 between green-yellow and pale-gold
    pulse = (u8)(pulse + 1);
    if (pulse >= 90) pulse = 0;
    {
        u8 phase = pulse < 45 ? pulse : (u8)(89 - pulse);
        u8 r     = (u8)(24 - (phase >> 1));
        u8 g     = (u8)(28 + (phase >> 3));
        u8 b     = (u8)(6  + (phase >> 1));
        u16 c2   = BGR555(r, g, b);
        u16 pal[4] = {
            victory_palette[0],
            victory_palette[1],
            c2,
            victory_palette[3],
        };
        palette_bg_load(0, pal);
        palette_bg_load(7, pal);
    }
}

#pragma bank 12
// TITLE screen — "QUINTRA" + "PRESS START". Pulses palette so the screen
// feels alive while waiting on player input.

#include <gb/gb.h>
#include <gb/cgb.h>
#include <gbdk/console.h>
#include <gbdk/font.h>

#include "audio/music.h"
#include "audio/jingle.h"
#include "audio/sfx.h"
#include "core/types.h"
#include "game/attract.h"
#include "game/loop.h"
#include "game/room.h"
#include "game/sram.h"
#include "game/spawn_reach.h"
#include "game/title.h"
#include "game/duel.h"
#include "game/fight_relief.h"
#include "game/run_state.h"
#include "game/version.h"
#include "render/palette.h"
#include "render/text.h"
#include "render/tiles.h"
#include "game/boss_rush.h"
#include "render/lcd_veil.h"
#include "render/title_page.h"

BANKREF(title_enter)

// Cached at enter so tick doesn't hit SRAM every frame
static u8 has_save;

// WRAM is full: the pulse borrows reach_queue scratch (game/spawn_reach.h).
#define pulse_phase (SCRATCH_TITLE_PULSE[0])

// "Title vibe" palette: deep purple background, lilac highlight, white text.
// Color 0: background (deep indigo)
// Color 1: shadow / mid (purple)
// Color 2: pulsing accent (cycles between magenta/cyan)
// Color 3: text (near-white)
static const u16 title_palette_steady[4] = {
    BGR555( 1,  0,  5),    // 0: deep indigo
    BGR555( 6,  2, 14),    // 1: purple
    BGR555(20,  8, 26),    // 2: magenta-pink (starting)
    BGR555(30, 30, 31),    // 3: near-white
};

// 0 = main title, 1 = records, 2/3 = first-run help pages, 4 = Boss Rush
// records (RIGHT from records; A there starts a rush).
static u8 showing_records;
static u8 title_obj_committed;
static u8 showing_stage_warp;
static u8 lore_beat;
static u8 lore_hold;
static u16 title_idle;   // frames with no key held (attract timer)

u8 title_stage_warp = 0xFF;
// Set when WATCH INTRO leaves the records page: the title comes back to it.
static u8 title_reopen_records;

#define N_LORE_BEATS 7
#define TITLE_SPIRIT_COUNT 5
#define TITLE_SPIRIT_SPRITES 4

// A living lineup makes the opening myth about people rather than only text.
// Five complete 16x16 metasprites fit above the logo and reuse the in-game hero
// atlas. Parking them on every exit keeps that procession out of class select.
static const u8 title_spirit_x[TITLE_SPIRIT_COUNT] = { 24, 52, 80, 108, 136 };


static void title_hide_spirits(void) {
    u8 i;
    // The spirits occupy objects 0..19. GAME OVER and VICTORY only clear the
    // LCDC sprite enable, so the previous fight stays queued in shadow OAM.
    // A Colossus drawn after its own shots leaves its bottom row in slots
    // 20..23, on the PRESS START line. The pellets that pushed it there,
    // Cinder vents, Void shots, and the wide Frost body use the rest of the
    // table. Parking all 40 objects here keeps both the clipped body and
    // those bullets off the title when sprites are shown again.
    for (i = 0; i < 40; ++i)
        move_sprite(i, 0, 0);
}

static void title_draw_spirits(void) {
    u8 spirit, part;
    // Staggered step poses and a one-pixel wave give the five champions a
    // quiet procession without consuming runtime entities or animation data.
    for (spirit = 0; spirit < TITLE_SPIRIT_COUNT; ++spirit) {
        u8 id = (u8)(spirit * TITLE_SPIRIT_SPRITES);
        u8 base = (u8)(((pulse_phase + spirit * 9u) & 0x10)
            ? SPR_CLASS_WALK_BASE : SPR_CLASS_BASE);
        u8 y = (u8)(31 + (((pulse_phase + spirit * 13u) & 0x18) == 0x18));
        base = (u8)(base + spirit * SPR_CLASS_STRIDE);
        for (part = 0; part < TITLE_SPIRIT_SPRITES; ++part) {
            set_sprite_tile((u8)(id + part), (u8)(base + part));
            move_sprite((u8)(id + part),
                (u8)(title_spirit_x[spirit] + ((part & 1) ? 8 : 0)),
                (u8)(y + ((part >= 2) ? 8 : 0)));
        }
    }
}

static void title_set_spirit_props(void) {
    u8 spirit, part;
    for (spirit = 0; spirit < TITLE_SPIRIT_COUNT; ++spirit) {
        u8 id = (u8)(spirit * TITLE_SPIRIT_SPRITES);
        for (part = 0; part < TITLE_SPIRIT_SPRITES; ++part)
            set_sprite_prop((u8)(id + part), (u8)(spirit + 1));
    }
}

static void title_init_spirits(void) {
    tiles_load_all_class_sprites();
    title_set_spirit_props();
    palette_obj_cache_title();
    title_draw_spirits();
}

static void render_lore_beat(void) {
    // The founding myth as a tiny, animated intro story. It lives on the title
    // so START can skip it immediately and repeat runs never inherit a cutscene.
    // Clear the complete rows. "FIVE SEAL THE RIFT" begins at x=2 and its
    // final T reaches column 19; the former x=1/18-cell erase left that T
    // attached to later beats (for example "ERE ALL NAMES FADET").
    gotoxy(0, 8); text_write("                    ");
    gotoxy(0, 9); text_write("                    ");
    switch (lore_beat) {
        case 0: gotoxy(2, 8); text_write("WHEN THE SKY TORE"); gotoxy(2, 9); text_write("FIVE SPIRITS WOKE"); break;
        // State the five spirits' charge before naming the catastrophe they
        // must stop.  This keeps the seven-beat procession readable even for
        // a player who skips it after a single pass.
        case 1: gotoxy(2, 8); text_write("FIVE ARE CHOSEN"); gotoxy(1, 9); text_write("TO BEAR THE SPARKS"); break;
        case 2: gotoxy(3, 8); text_write("BIND THE RIFT"); gotoxy(1, 9); text_write("ERE ALL NAMES FADE"); break;
        case 3: gotoxy(2, 8); text_write("FANG GUARDS FLAME"); gotoxy(2, 9); text_write("SCALE HOLDS STONE"); break;
        case 4: gotoxy(2, 8); text_write("WING READS SHADOW"); gotoxy(1, 9); text_write("FIN REMEMBERS TIDE"); break;
        case 5: gotoxy(2, 8); text_write("STING DEFIES ROT"); gotoxy(2, 9); text_write("FIVE SEAL THE RIFT"); break;
        default: gotoxy(1, 8); text_write("CHOOSE YOUR VESSEL"); gotoxy(2, 9); text_write("REKINDLE THE DAWN"); break;
    }
}

static void render_title(void) {
    cls();
    // Layout: 20 cols × 18 rows. Center "QUINTRA" (7 chars) at col 6.
    gotoxy(6, 4);
    text_write("QUINTRA");
    gotoxy(5, 6);
    text_write("THE  ROGUELIKE");
    render_lore_beat();
    if (has_save) {
        gotoxy(4, 11);
        text_write("A     CONTINUE");
        gotoxy(4, 13);
        text_write("START NEW RUN");
    } else {
        gotoxy(4, 12);
        text_write("PRESS  START");
    }
    // Keep the records affordance and version on separate centred rows.  The
    // old packed "SEL RECORD v0..." footer read as broken leftover text and
    // was easily mistaken for the stray glyph reported at the right edge.
    // The version line avoids the bottom-right cell, where the GBDK console
    // would wrap and scroll.
    gotoxy(4, 15); text_write("B  BOSS RUSH");
    gotoxy(1, 16); text_write("SELECT RECORDS+HELP");
    // Centred; scripts/quintra_version.py keeps it to 18 characters, so it
    // never reaches column 19 (#2082).
    gotoxy((u8)((20u - (sizeof(QUINTRA_VERSION) - 1u)) >> 1), 17);
    text_write(QUINTRA_VERSION);
    // Personal score belongs on SELECT → Records. Keeping it off the title
    // preserves the lore tableau instead of leaving a bare persistent number
    // stranded in the lower middle of the screen.
}

static void render_help(void) {
    title_help_dress(showing_records);
    if (showing_records == 2) {
        gotoxy(1, 3); text_write("D PAD   MOVE / AIM");
        gotoxy(1, 5); text_write("A       PRIMARY/MAX");
        gotoxy(1, 7); text_write("B TAP   SPELL 1 MP");
        gotoxy(1, 8); text_write("B HOLD  WARD  2+ MP");
        gotoxy(1, 10); text_write("A+B   OATH USES MP");
        gotoxy(1, 11); text_write("FULL MP CONVERGENCE");
        gotoxy(1, 13); text_write("2X D PAD = DASH");
        gotoxy(1, 15); text_write("START PACK SEL MAP");
        gotoxy(2, 17); text_write("A NEXT   B BACK");
    } else {
        gotoxy(1, 3); text_write("FIND THE SIGIL KEY");
        gotoxy(1, 5); text_write("CLEAR THE COLOSSUS");
        gotoxy(1, 7); text_write("CROSS RIFTWILD");
        gotoxy(1, 9); text_write("SECRETS HIDE ECHOES");
        gotoxy(1, 11); text_write("MAP+A ASK YOUR ECHO");
        gotoxy(1, 13); text_write("PACK>GEAR>STATUS");
        gotoxy(1, 15); text_write("GBC-BORN FIVE OATHS");
        gotoxy(2, 17); text_write("A RECORDS B BACK");
    }
}

static void title_load_bg_palettes(const u16 *pal) {
    u8 slot;
    // The map uses palette 0, and palette 7 mirrors it for the font. Slots
    // 1..6 are unreferenced, but GAME OVER used to leave the dungeon floor,
    // walls, crack glow, and HUD colors sitting in them.
    for (slot = 0; slot < 8; ++slot)
        palette_bg_load(slot, pal);
}

void title_enter(void) {
    DISPLAY_OFF;
    rush_state = RUSH_OFF;   // backing out of a rush (e.g. from PICK) ends it
    // And backing out of class select, his duel, with what it switched off.
    duel_pending = duel_on = duel_rush = 0;
    colossus_soak_carry = 0;
    VBK_REG = 0;

    title_load_bg_palettes(title_palette_steady);

    font_init();
    {
        font_t f = font_load(font_min);   // tiny font into VRAM
        font_set(f);
    }

    has_save = sram_run_valid();
    showing_records = 0;
    showing_stage_warp = 0;
    title_stage_warp = 0xFF;
    title_cheat_reset();
    lore_beat = 0;
    lore_hold = 0;
    title_idle = 0;
    render_title();
    palette_bg_fill_attrs(0);
    title_duel_enter();

    pulse_phase          = 0;
    title_obj_committed  = 0;
    title_hide_spirits();
    title_init_spirits();
    if (title_reopen_records) {
        // Back from WATCH INTRO: land where it was launched.
        title_reopen_records = 0;
        showing_records = 1;
        title_records_render(1);
    }

    music_play_title();
    SHOW_SPRITES;
    SHOW_BKG;
    DISPLAY_ON;
    // OBJ palettes are reloaded in title_draw once the LCD is on.
    // wait_vbl_done() here would consume a frame before loop_run starts
    // and shift loop_frame_counter, which is the New Game seed.
}

void title_exit(void) {
    /* Do not keep writing title OBJ palettes over the next screen. */
    palette_obj_pending_commit = 0;
    title_hide_spirits();
}

// Back from a page that title_page_restore() has left black: the main title.
static screen_id_t title_back(void) {
    showing_records = showing_stage_warp = 0;
    render_title();
    title_draw_spirits();
    title_duel_enter();          // the hint's gold, too
    lcd_veil_down_sprites();
    return SCREEN_SELF;
}

screen_id_t title_tick(u8 keys, u8 pressed) {
    // Attract: 12 s untouched on the main title plays the intro or a demo.
    if (showing_records || showing_stage_warp) title_idle = 0;
    else if (keys) title_idle = 0;
    else if (++title_idle >= ATTRACT_TITLE_IDLE && !attract_mute)
        return attract_begin();
    if (showing_stage_warp) {
        screen_id_t result;
        if (!pressed) return SCREEN_SELF;
        result = title_cheat_tick(pressed);
        if (result == SCREEN_TITLE) {
            // It left the page black, in the title's colours (rift_index.c).
            return title_back();
        }
        return result;
    }
    // Records page: SELECT toggles, B backs out. Blocks run-start inputs
    // so a stray START on the stats page doesn't launch a game.
    if (showing_records) {
        if (showing_records == 1 && (pressed & J_RIGHT)) {
            showing_records = 4;
            sfx_play_cue(SFX_CUE_CURSOR);
            rush_records_render();
            return SCREEN_SELF;
        }
        if (showing_records == 4 && (pressed & J_A)) {
            title_page_leave();
            return rush_start_from_title();
        }
        if (showing_records == 1 && (pressed & J_START)) {
            // Rewatch the lore intro; A, B or START skip it, and the title
            // reopens on this page when it ends.
            sfx_play_cue(SFX_CUE_CONFIRM);
            title_reopen_records = 1;
            title_page_restore();
            lcd_veil_down();
            return intro_watch();
        }
        if (pressed & (J_B | J_START | J_SELECT)) {
            sfx_play_cue(SFX_CUE_CANCEL);
            title_page_restore();
            return title_back();
        }
        if (showing_records == 4 && (pressed & J_LEFT)) {
            showing_records = 1;
            sfx_play_cue(SFX_CUE_CURSOR);
            title_records_render(0);
        } else if (showing_records == 1 && (pressed & J_A)) {
            showing_records = 2;
            sfx_play(SFX_DOOR);
            render_help();
        } else if (showing_records == 2 && (pressed & J_A)) {
            showing_records = 3;
            sfx_play(SFX_DOOR);
            render_help();
        } else if (showing_records == 3 && (pressed & J_A)) {
            showing_records = 1;
            sfx_play(SFX_DOOR);
            title_records_render(0);
        }
        return SCREEN_SELF;
    }

    // B: Boss Rush (test build: always offered on the title), or with UP the
    // way into the Rift Index (#1817). The spiral code's own B passes through.
    // An A waits its turn there too: with UP and B it is Solmar's (#1930).
    if (title_hold || (pressed & (J_A | J_B))) {
        u8 held = title_rift_hold(keys, pressed);
        if (held == TITLE_HOLD_RUSH) return rush_start_from_title();
        if (held == TITLE_HOLD_OPEN) goto rift_index;
        if (held == TITLE_HOLD_DUEL) {
            duel_pending = 1;            // class select, then his arena
            title_stage_warp = BOSSES_TO_WIN - 1u;   // with a last stage's gear
            sfx_play_cue(SFX_CUE_CONFIRM);
            music_stop();
            return SCREEN_CLASS_SELECT;
        }
        if (held == TITLE_HOLD_CONTINUE) pressed = J_A;
        else if (held) return SCREEN_SELF;
    }
    // Ask the cold recognizer only when a code-relevant edge arrives. Consume
    // the terminal A here before it can trigger CONTINUE below.
    {
        u8 code_key = (u8)(pressed
            & (J_UP | J_DOWN | J_LEFT | J_RIGHT | J_B | J_A));
        if (code_key && title_cheat_code_input(code_key)) goto rift_index;
    }
    if (pressed & J_SELECT) {
        showing_records = 1;
        sfx_play_cue(SFX_CUE_CONFIRM);
        // The records page owns the whole text field. Park the title tableau
        // instead of letting the five heroes float over personal statistics.
        title_records_render(1);
        return SCREEN_SELF;
    }
    // Resume the suspended run (room regenerates from the saved seed +
    // counter; hud_init runs in room_enter, so RUN_INIT is skippable).
    if ((pressed & J_A) && has_save && !sram_load_run()) {
        // The record failed its range checks and was wiped (#540). Drop the
        // dead CONTINUE line instead of leaving an A that does nothing.
        has_save = 0;
        sfx_play(SFX_REFUSE);
        render_title();
        title_draw_spirits();
        return SCREEN_SELF;
    }
    if ((pressed & J_A) && has_save) {
        // The title overwrote OBJ palettes and sprite tiles; force room_enter
        // to re-upload the stage identity even if a prior (dead) run had
        // already shown this stage (#425).
        room_stage_seen = 0xFF;
        room_continue_hold = ROOM_CONTINUE_HOLD_FRAMES;
        sfx_play(SFX_HEART);
        music_stop();
        // "Your adventure continues": the walk-in ditty plays on the room
        // reveal, and the stage music waits for it (#435).
        jingle_queue();
        return SCREEN_ROOM;
    }
    if (pressed & J_START) {
        title_stage_warp = 0xFF;
        sfx_play_cue(SFX_CUE_CONFIRM);
        music_stop();
        return SCREEN_CLASS_SELECT;
    }
    return SCREEN_SELF;

rift_index:
    showing_stage_warp = 1;
    sfx_play(SFX_CLEAR);
    title_hide_spirits();
    title_cheat_begin();
    return SCREEN_SELF;
}

void title_draw(void) {
    // Pulse color index 2 — cycles through a magenta/cyan ramp every ~90 frames.
    // Triangle wave: 0..45 magenta-ish, 45..89 cyan-ish.
    pulse_phase = (u8)(pulse_phase + 1);
    if (pulse_phase >= 90) pulse_phase = 0;

    // The Rift Index has all eight BG palettes.
    if (showing_stage_warp) { title_cheat_draw(); return; }
    if (showing_records) return;         // and so have Records and its pages
    if (title_duel && (pulse_phase == 0 || pulse_phase == 45)) title_duel_hint(pulse_phase);

    // OAM updates are deliberately coarse: the tableau reads as a living
    // procession at 7.5 Hz while leaving nearly all title frames untouched.
    if ((pulse_phase & 7) == 0)
        title_draw_spirits();

    // Change the vow every three pulse cycles. The palette continues moving
    // between beats, giving the lore tableau a simple hardware-cheap animation.
    if (pulse_phase == 0) {
        if (++lore_hold >= 3) {
            lore_hold = 0;
            lore_beat = (u8)((lore_beat + 1) % N_LORE_BEATS);
            render_lore_beat();
        }
    }

    {
        u8  phase    = pulse_phase < 45 ? pulse_phase : (u8)(89 - pulse_phase);
        u8  r        = (u8)(20 - (phase >> 1));     // 20 → ~0
        u8  g        = (u8)(4  + (phase >> 1));     // 4 → ~26
        u8  b        = (u8)(26 - (phase >> 2));     // 26 → 15
        u16 c2       = BGR555(r, g, b);
        u16 pal[4] = {
            title_palette_steady[0],
            title_palette_steady[1],
            c2,
            title_palette_steady[3],
        };
        // Solmar wakes (#1930): the dark warms to amber and settles back.
        if (title_flash) {
            u8 w = (u8)(--title_flash >> 1);
            pal[0] = BGR555(w, (u8)(w >> 1), 0);
        }
        palette_bg_load(0, pal);
        palette_bg_load(7, pal);
    }
    // Arm a multi-frame VBlank commit after LCD-on. The LCD-off load in
    // title_enter is dropped on this core for some slots, and mid-frame
    // reloads were zeroing later palettes. The burst runs after the loop's
    // existing wait_vbl_done(), so loop_frame_counter is unchanged.
    if (!title_obj_committed) {
        title_set_spirit_props();
        palette_obj_cache_title();
        palette_obj_pending_commit = PALETTE_OBJ_COMMIT_PASSES;
        title_obj_committed = 1;
    }
}

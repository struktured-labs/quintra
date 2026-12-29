#pragma bank 66   /* roomy; banks 1-63 are full or nearly so */
// Apart from bank 12 (title), which made room for the attract idle timer.
// The two ways into the hidden stage select, the Rift Index (rift_index.c). Input stays
// in title.c so an idle title never pays a far call merely to track a code.

#include <gb/gb.h>
#include <gbdk/console.h>

#include "audio/sfx.h"
#include "core/types.h"
#include "game/loop.h"
#include "game/player.h"
#include "game/class_select.h"
#include "game/solmar.h"
#include "game/sram.h"
#include "game/title.h"
#include "game/will.h"
#include "render/palette.h"
#include "render/text.h"

static u8 code_pos;

// Trace a crooked loop in both directions before sealing it with B, A. It is
// a Quintra-specific "rift spiral", memorable without borrowing another
// game's famous sequence or appearing during ordinary menu use.
static const u8 code[10] = {
    J_UP, J_RIGHT, J_DOWN, J_LEFT, J_RIGHT,
    J_UP, J_LEFT, J_DOWN, J_B, J_A,
};

void title_cheat_reset(void) BANKED {
    code_pos = 0;
    title_hold = 0;
}

u8 title_cheat_code_input(u8 key) BANKED {
    if (key == code[code_pos]) code_pos++;
    else code_pos = (key == J_UP) ? 1 : 0;
    if (code_pos < (u8)sizeof(code)) return 0;
    code_pos = 0;
    return 1;
}

// What is held on the main title: UP and B for two seconds open the Rift Index
// (#1817; it was START for five, which makes a Bluetooth pad pair or switch
// off), and UP, A and B for ten unlock Solmar until power-off (#1930). B alone
// is Boss Rush and A alone CONTINUE. Nobody presses two buttons in one frame,
// so a lone A or B waits up to GRACE frames for company. Letting it go starts
// its own thing at once: a tap loses nothing. Once Solmar is unlocked, DOWN and B
// for two seconds are his duel's (#1915); until then DOWN is not looked at.
//
// title.c calls this on an A or B press and while title_hold is set. The counts
// are VBlanks, so a pass that runs long does not make a hold longer.
#define GRACE     8u
#define HOLD_RIFT 120u          // frames with UP and B down, and A up
#define HOLD_SOL  600u          // frames with all three down
#define HOLD_TICK 30u           // the words and the first tick, then each tick
#define FLASH     40u

#define H_LONE  1u              // A or B, alone so far
#define H_RIFT  2u              // UP and B
#define H_PAIR  3u              // A with UP or with B: only all three mean more
#define H_SOL   4u              // all three
#define H_SPENT 5u              // let go: nothing starts until A and B are up
#define H_DUEL  6u              // DOWN and B, once Solmar is unlocked (#1915)

u8 title_hold;                  // 0 none, else H_*
u8 title_flash;                 // title_draw warms the page while this runs
u8 title_duel;                  // Solmar is unlocked: DOWN and B are his duel's
static u8 since, next_tick, lead;
static u16 held;                // frames of H_SOL

static void words(const char *text) { gotoxy(4, 14); text_write(text); }

// The hint, left of "B  BOSS RUSH": an arrow down, and a spark that blinks.
#define HINT_X    1u
#define HINT_Y    15u
#define T_HINT    120u          // BG bank 1: free on the title
#define HINT_PAL  6u            // the page's own palettes are all alike: this one is gold
static const u16 hint_gold[4] = {
    BGR555(1, 0, 5), BGR555(16, 9, 2), BGR555(26, 17, 4), BGR555(31, 26, 8)
};
static const u8 hint_art[48] = {
    0x18, 0x18, 0x18, 0x18, 0x18, 0x18, 0x18, 0x18, 0x7E, 0x7E, 0x3C, 0x3C, 0x18, 0x18, 0x00, 0x00,
    0x00, 0x00, 0x08, 0x08, 0x08, 0x08, 0x3E, 0x3E, 0x08, 0x08, 0x08, 0x08, 0x00, 0x00, 0x00, 0x00,
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x08, 0x08, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
};

void title_duel_hint(u8 beat) BANKED {
    u8 t[2], a[2] = { 0x08 | HINT_PAL, 0x08 | HINT_PAL };
    if (!title_duel) return;
    t[0] = (u8)(T_HINT + (beat ? 2u : 1u));
    t[1] = T_HINT;
    set_bkg_tiles(HINT_X, HINT_Y, 2, 1, t);
    VBK_REG = 1;
    set_bkg_tiles(HINT_X, HINT_Y, 2, 1, a);
    VBK_REG = 0;
}

void title_duel_enter(void) BANKED {
    // solmar_unlocked() reads the trophies class select shows.
    sram_meta_hero_trophies(class_select_hero_wins, class_select_hero_tier);
    title_duel = solmar_unlocked();
    VBK_REG = 1;
    set_bkg_data(T_HINT, 3, hint_art);
    VBK_REG = 0;
    if (title_duel) palette_bg_load(HINT_PAL, hint_gold);
    title_duel_hint(0);
}

static void unlock(void) {
    u8 level = player.will_level;
    solmar_session_unlock = 1;
    title_duel_enter();
    title_flash = FLASH;
    words("SOLMAR WAKES");
    // The full gauge's four low, soft notes (sfx_will.c). No run is on.
    player.will_level = WILL_LEVEL_CAP;
    sfx_play_will_bank();
    player.will_level = level;
}

u8 title_rift_hold(u8 keys, u8 pressed) BANKED {
    u8 k = keys & (title_duel ? (J_UP | J_DOWN | J_A | J_B) : (J_UP | J_A | J_B));
    u8 t = (u8)(g_vbl_epoch - since);
    if (!(k & J_B)) k &= (u8)~J_DOWN;     // a thumb on DOWN takes nothing from A
    if (!title_hold) {
        // The spiral code's own B and A, unless UP says otherwise.
        if (!(pressed & (J_A | J_B))
            || (!(k & J_UP) && ((code_pos == 8u && (pressed & J_B))
                || (code_pos == 9u && (pressed & J_A))))) return TITLE_HOLD_NONE;
        title_hold = H_LONE;
        lead = pressed & J_B ? J_B : J_A;
        since = g_vbl_epoch;
        t = 0;
    }
    if (title_hold == H_SPENT) {
        if (!(k & (J_A | J_B))) title_cheat_reset();
        return TITLE_HOLD_BUSY;
    }
    if (k == (J_UP | J_A | J_B)) {
        if (title_hold != H_SOL) {
            if (title_hold == H_RIFT && next_tick != HOLD_TICK) words("            ");
            title_hold = H_SOL;
            since = g_vbl_epoch;
            held = 1;
            return TITLE_HOLD_BUSY;
        }
        since = g_vbl_epoch;
        held += t;
        if (held >= HOLD_SOL) {
            title_hold = H_SPENT;
            unlock();
        }
        return TITLE_HOLD_BUSY;
    }
    if (title_hold == H_LONE) {
        if (!(k & lead) || (k == lead && t >= GRACE)) {
            title_hold = 0;
            return lead == J_B ? TITLE_HOLD_RUSH : TITLE_HOLD_CONTINUE;
        }
        if (k == lead) return TITLE_HOLD_BUSY;
        title_hold = k == (J_UP | J_B) ? H_RIFT : k == (J_DOWN | J_B) ? H_DUEL : H_PAIR;
        since = g_vbl_epoch;
        next_tick = HOLD_TICK;
        return TITLE_HOLD_BUSY;
    }
    if (title_hold == H_PAIR && (k == (J_A | J_B) || k == (J_UP | J_A)))
        return TITLE_HOLD_BUSY;
    if (k != (title_hold == H_RIFT ? (J_UP | J_B) : (J_DOWN | J_B))
        || (title_hold != H_RIFT && title_hold != H_DUEL)) {
        // B let go before KEEP HOLDING was a tap, DOWN or not.
        if (title_hold == H_DUEL && !(k & J_B) && next_tick == HOLD_TICK) {
            title_cheat_reset();
            return TITLE_HOLD_RUSH;
        }
        // Dropped: the plain title, with nothing of the code entered.
        if ((title_hold == H_RIFT || title_hold == H_DUEL) && next_tick != HOLD_TICK) words("            ");
        title_cheat_reset();
        if (k & (J_A | J_B)) title_hold = H_SPENT;
        return TITLE_HOLD_BUSY;
    }
    if (t >= HOLD_RIFT - 1u) {       // t is 0 on the first of them
        u8 duel = title_hold == H_DUEL;
        title_cheat_reset();
        return duel ? TITLE_HOLD_DUEL : TITLE_HOLD_OPEN;
    }
    if (t >= next_tick) {
        if (next_tick == HOLD_TICK) words("KEEP HOLDING");
        next_tick = (u8)(next_tick + HOLD_TICK);
        sfx_play_cue(SFX_CUE_CURSOR);
    }
    return TITLE_HOLD_BUSY;
}

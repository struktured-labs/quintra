#pragma bank 17   /* swapped with riftwild_mission.c so bank 37 keeps its 256-byte floor after caster_ai.c moved in */
// Boss Rush in-arena title card (lane 14). Each rush arena opens with a
// four-row band that slides up from under the HUD, names the boss, and
// slides away. The fight is held while it shows (like the major-reward
// tableau: AI, hazards and the rush split clock stand still), the arena
// stays dimmed from its entry drama, and the light pops as the band leaves.
//
//   row 1  COLOSSUS    3 OF 10      (Will violet; MP blue for Hexa)
//   row 2       KILN KING           (HUD gold / red)
//   row 3     THE KILN KING         (MP blue)
//
// Window, not BG: the HUD is window row 0 at WY 136; lowering WY to 104
// shows rows 0..4, so the HUD rides on top of the band and the arena above
// it is untouched. Rows 1..4 are free in ROOM (the bark strip uses row 1,
// and barks never run in a boss room).
//
// Room VRAM holds no font: the text uses the HUD's letter tiles (A-I K-P
// R-X, digits) like the barks. Y has no HUD tile, so the card builds one in
// a free VRAM bank 1 slot from the arms of X and the stem of T.
//
// State is bark_state (one WRAM byte at the stack floor; free in boss rooms):
// 0 armed (hud_init re-arms on a fresh room), 1 spent, 0x80 | t while the
// band shows, t counting 2-frame units.
//
// Off in the campaign (the door card covers it), with cutscenes off, and
// under attract_mute (the PyBoy harness; test_rush_card.py opts back in).

#include <gb/gb.h>

#include "core/types.h"
#include "game/attract.h"
#include "game/bark.h"
#include "game/boss_rush.h"
#include "game/player.h"
#include "game/procgen.h"
#include "game/run_state.h"
#include "game/rush_card.h"
#include "game/vignette.h"
#include "game/will.h"
#include "input/input.h"
#include "render/hud.h"
#include "render/tiles.h"

#define RC_ARMED   0
#define RC_SPENT   1
#define RC_IN      8u       // units: slide up, 4 px per unit
#define RC_GUARD   12u      // 24 frames before a held A or B skips
#define RC_OUT     68u      // slide down from here (~2.3 s held)
#define RC_END     76u
#define RC_WY      104u
#define HUD_WY     136u
#define RC_Y_TILE  250u     // VRAM bank 1, free in every rush arena
#define RC_PAL_TAG   5u
#define RC_PAL_NAME  7u
#define RC_PAL_EPI   6u

// Names: lane 15's finals (as on the Colossus door card). Epithets: the
// lore drafts' NAME / EPITHET card rule; Hexa keeps "THE SIXTH".
static const char *const rc_name[RUSH_BOSSES] = {
    "HARKSTONE", "BRIAR CROWN", "KILN KING", "RIMEWEAVER", "BOGHEART",
    "DUSKHARROW", "SUN GOLEM", "BLOOD HYDRA", "THE UNNAMER", "HEXA DRAGMAR",
};
static const char *const rc_epithet[RUSH_BOSSES] = {
    "IT HEARS YOUR NAME", "COIL OF THE ROOTS", "THE KILN KING",
    "IT BINDS THE THAW", "THE DROWNED PULSE", "SCYTHE AT THE GATE",
    "NOON WITHOUT END", "THREE MOUTHS BLEED", "LORD OF THE VOID",
    "THE SIXTH",
};

// 'A'..'Z' -> HUD tile; HUD_BLANK where the HUD has no letter (J Q Z).
static const u8 rc_letters[26] = {
    BGT_AREA_A, HUD_STATUS_B, HUD_STATUS_C, BGT_AREA_D, BGT_AREA_E,
    BGT_AREA_F, BGT_AREA_G, BGT_AREA_H, BGT_AREA_I, HUD_BLANK,
    BGT_AREA_K, BGT_AREA_L, BGT_AREA_M, BGT_AREA_N, BGT_AREA_O,
    BGT_AREA_P, HUD_BLANK, BGT_AREA_R, HUD_STATUS_S, BGT_AREA_T,
    HUD_STATUS_U, BGT_AREA_V, BGT_AREA_W, HUD_STATUS_X, RC_Y_TILE,
    HUD_BLANK,
};

// One 40-byte line buffer on rc_draw's stack (no spare WRAM): b[0..19]
// tiles, b[20..39] attributes.
#define RC_ATTR 20u

static void rc_clear(u8 *b, u8 pal) {
    u8 i;
    for (i = 0; i < 20; ++i) { b[i] = HUD_BLANK; b[RC_ATTR + i] = pal; }
}

static void rc_put(u8 *b, u8 col, const char *s, u8 pal) {
    for (; *s && col < 20; ++col, ++s) {
        char c = *s;
        b[RC_ATTR + col] = pal;
        if (c >= 'A' && c <= 'Z') {
            b[col] = rc_letters[c - 'A'];
            if (c == 'Y') b[RC_ATTR + col] = (u8)(pal | 0x08);   // bank 1
        } else if (c >= '0' && c <= '9') {
            b[col] = (u8)(HUD_DIGIT_0 + (c - '0'));
        }
    }
}

static void rc_center(u8 *b, const char *s, u8 pal) {
    u8 n = 0;
    while (s[n]) ++n;
    rc_clear(b, pal);
    rc_put(b, (u8)((20u - n) >> 1), s, pal);
}

static void rc_flush(u8 *b, u8 y) {
    VBK_REG = 0; set_win_tiles(0, y, 20, 1, b);
    VBK_REG = 1; set_win_tiles(0, y, 20, 1, b + RC_ATTR);
    VBK_REG = 0;
}

// Y = the top three rows of X (the arms) over the stem of T. Read VRAM
// directly:
// get_bkg_data would pull GBDK's reader into the full home bank.
static void rc_make_y(void) {
    u8 v[16];
    u8 i;
    u8 *base = (LCDC_REG & LCDCF_BG8000) ? (u8 *)0x8000 : (u8 *)0x9000;
    const u8 *px = base + (u16)HUD_STATUS_X * 16u;
    const u8 *pt = base + (u16)BGT_AREA_T * 16u;
    VBK_REG = 0;
    for (i = 0; i < 16; ++i) {
        u8 c;
        // No interrupt between the wait and the read: it could end in mode 3.
        __critical {
            while (STAT_REG & STATF_BUSY) {}
            c = (i < 6) ? px[i] : pt[i];
        }
        v[i] = c;
    }
    VBK_REG = 1;
    set_bkg_data(RC_Y_TILE, 1, v);
    VBK_REG = 0;
}

static void rc_draw(u8 k) {
    u8 b[40];
    u8 i;
    rc_make_y();
    rc_clear(b, RC_PAL_TAG);
    rc_put(b, 1, k < 9 ? "COLOSSUS" : "FINAL", RC_PAL_TAG);
    if (k < 9) {
        char d[2];
        d[0] = (char)('1' + k);
        d[1] = 0;
        rc_put(b, 12, d, RC_PAL_TAG);
    } else {
        rc_put(b, 11, "10", RC_PAL_TAG);
    }
    rc_put(b, 14, "OF 10", RC_PAL_TAG);
    // The boss may wear palettes 5 and 6 (hud_lent.c): the band is then all on
    // the HUD's own. room_tick, which looks and redraws the
    // Will lane, is held while the band is up.
    // Recolour in place: SDCC 4.5 garbled a stack-held palette passed as
    // rc_put's fourth argument.
    hud_redraw_action_charge(player.will_charge, WILL_MAX);
    if (hud_lent & HUD_LENT_WILL)
        for (i = RC_ATTR; i < 40; ++i) b[i] = RC_PAL_NAME;
    rc_flush(b, 1);
    rc_center(b, rc_name[k], RC_PAL_NAME);
    rc_flush(b, 2);
    rc_center(b, rc_epithet[k], RC_PAL_EPI);
    if (hud_lent & HUD_LENT_MP)
        for (i = RC_ATTR; i < 40; ++i)
            b[i] = (u8)((b[i] & 0x08) | RC_PAL_NAME);    // Y is in bank 1
    rc_flush(b, 3);
    rc_clear(b, RC_PAL_NAME);
    rc_flush(b, 4);
}

extern u8 room_paused;              // room.c: room_tick holds while set
extern u8 room_run_clock_fraction;  // room.c: frames toward the next second

// Called every frame from room_draw (room_draw_overlays). While the band
// shows it holds the next room_tick (room_paused) and hands back the frame
// the clock just counted, so card time is not fight time. Returns nonzero
// while the band shows.
u8 rush_card_hold(void) BANKED {
    u8 t;
    if (!rush_active || bark_state == RC_SPENT) return 0;
    if (bark_state == RC_ARMED) {
        if (!procgen_current_room_is_boss || attract_mute
                || vignette_cutscenes_off()) {
            bark_state = RC_SPENT;
            return 0;
        }
        t = run_state.bosses_beaten;
        if (t >= RUSH_BOSSES) t = RUSH_BOSSES - 1;
        rc_draw(t);
        bark_state = 0x80;
    }
    if (room_run_clock_fraction) room_run_clock_fraction--;
    t = (u8)(bark_state & 0x7F);
    if (t >= RC_END) {
        WY_REG = HUD_WY;
        bark_state = RC_SPENT;
        room_paused = 0;
        return 0;
    }
    room_paused = 1;
    // room_tick reads START/SELECT/A edges before it checks room_paused
    // (an A there can run the Law-altar path: a >1 s stall in the Hexa
    // sanctum). Marking every key as already held makes the next
    // input_poll report no edges, so the card reads held A/B instead.
    if (t >= RC_GUARD && t < RC_OUT
            && (input_keys & (J_A | J_B)))
        t = RC_OUT;
    else if (sys_time & 1)
        ++t;
    bark_state = (u8)(0x80 | t);
    if (t < RC_IN) WY_REG = (u8)(HUD_WY - 4u * (t + 1u));
    else if (t < RC_OUT) WY_REG = RC_WY;
    else WY_REG = (u8)(RC_WY + 4u * (t - RC_OUT + 1u));
    input_keys = 0xFF;
    return 1;
}

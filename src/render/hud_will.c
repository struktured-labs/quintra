#pragma bank 21

// The Will lane (window columns 12..15): the stored-tier digit with its
// mastery pips, then a 21-step fill bar (#1683, #1740).
//
// Every state is a shape first, because the BG-tile Colossi and Hexa own BG
// palette 5 (this lane's). Color 3 is the bright ink (digit, fill), color 2
// the dark trough, color 1 the frame and glint, and the palette climbs with
// the tier: violet, pink, orange, gold, mint. In those arenas the lane is on
// the HUD's palette 7 instead (hud_lent.c): gold ink, black trough, steel.
//
//   charging   the fill is the charge, to the pixel, behind a lit leading
//              edge: no easing, or a bar that lags the charge banks half
//              full (#1814)
//   a bank     the whole lane flashes once, solid (WILL_FLASH beats). The
//              next tier is filling already, so the bar is handed back at
//              once and the digit alone blinks on (WILL_POP beats)
//   stored     a glint runs along the fill and the digit hops, both faster
//              per tier
//   MAX lock   a padlock replaces the digit and the trough empties; no
//              "A MAX" under it (#2060). It ends with a tier stored: the
//              digit blinks back and a ting plays (hud_will_ready.c), then
//              "A MAX" shows.
//
// Runs on every second room tick (a beat, hud.c), and under the padlock only
// when the fill has a pixel to move: it is on in every fight, and Briar
// Crown's room has no frames to spare. A cell is uploaded only when its
// own pixels change.
//
// Mastery strip (spec 2026-11-21-max-will-levels.md §3.5): the digit's cell
// carries the four pips stacked on its right edge, L1 at the bottom.

#include <gb/gb.h>

#include "core/types.h"
#include "game/picsean_vortex.h"
#include "game/player.h"
#include "game/powerup.h"
#include "game/room.h"
#include "game/will.h"
#include "game/will_levels.h"
#include "game/will_maxfx.h"
#include "render/hud.h"
#include "render/tiles.h"

extern u8 room_resume_flag;   // room.c

// Charge per bar pixel, 8.8 fixed: 256 * WILL_NEXT_MAX / HUD_BAR_STEPS, down.
// With aim()'s rounding up, pixel k comes at exactly ceil(k * max / 21), so
// the last one meets the bank and the padlock's slow beat cannot delay it.
static const u16 bar_step[4] = { 1097, 1462, 1828, 2194 };
// Beats between glints and the digit's hop bit, by tier.
static const u8 glint_period[5] = { 0, 48, 32, 24, 16 };
static const u8 hop_bit[5] = { 0, 16, 8, 8, 4 };
#define WILL_POP    18     // the digit: 4 beats inverted, then 2 off, 2 on
#define WILL_FLASH  4      // the first beats of it: the bar is solid too
#define WILL_PIP_FLASH 24  // a new pip blinks 4 beats on, 4 off

u8 hud_will_rest;
u8 hud_will_stale;         // the lane's cells or tiles may be someone else's
u8 hud_will_hint_owed;     // say A MAX once no filling bar is under it
u8 hud_will_up, hud_will_down;   // the fill moves at >= up and at < down
static u8 seen_level;      // 0xFF: adopt the next one without a strobe
static u8 pips_seen;       // 0xFF: adopt without a blink
static u8 pip_flash;
static u8 tile_key;
static u8 bar_px;          // fill shown, 0..HUD_BAR_STEPS
static u16 up_sum;         // (bar_px + 1) * bar_step + 255
static u8 was_full;
static u8 pop;
static u8 lock_seen;       // the MAX lock as the last beat saw it (#2060)
static u8 glint_t, hop_t;
static u8 bar_drawn[3];    // fill, glint and look now on the glass

static void draw_bar(u8 fill, u8 glint, u8 look) {
    if (!hud_will_stale && glint == bar_drawn[1] && look == bar_drawn[2]) {
        if (fill == bar_drawn[0]) return;
        // A pixel more and nothing else: under a MAX's padlock this runs in
        // a frame with no time left (#1813).
        if (glint == HUD_BAR_NO_GLINT && fill == (u8)(bar_drawn[0] + 1)) {
            hud_will_bar_step(fill, look);
            bar_drawn[0] = fill;
            return;
        }
    }
    // On palette 7 a locked fill has its own ink: a new look is a new bar.
    hud_will_bar(fill, glint, look, hud_will_stale
                 || ((look ^ bar_drawn[2]) & ((hud_lent & HUD_LENT_WILL)
                     ? (HUD_BAR_SOLID | HUD_BAR_LOCKED) : HUD_BAR_SOLID)));
    bar_drawn[0] = fill;
    bar_drawn[1] = glint;
    bar_drawn[2] = look;
}

void hud_will_reset(void) BANKED {
    hud_will_palette_reset();
    tile_key = 0xFF;
    hud_will_stale = 1;
    // The Compass draws over tile 124 too.
    powerup_pips_loaded = 0xFF;
    // A Pack, Compass or dialog resume keeps a blink, strobe or hint that is
    // still owed.
    if (room_resume_flag) return;
    pips_seen = 0xFF;
    pip_flash = 0;
    seen_level = 0xFF;
    pop = 0;
    hud_will_hint_owed = 0;
}

// Charge at which the shown fill grows and below which it shrinks. Kept for
// one fill and level, so a tick that moves nothing costs two compares. Call it
// at 0 pixels or for each pixel added.
static void aim(u8 level) {
    if (bar_px) {
        hud_will_down = hud_will_up;   // one pixel's top is the next's floor
    } else {
        hud_will_down = 0;
        up_sum = 255;                  // so the byte above it rounds up
    }
    up_sum += bar_step[level];
    hud_will_up = bar_px < HUD_BAR_STEPS ? (u8)(up_sum >> 8) : 0xFF;
}

// The fill for a gauge that jumped: a bank, a spent MAX, a new room.
static void restart(u8 level, u8 full) {
    if (full) {
        bar_px = HUD_BAR_STEPS;
        hud_will_up = 0xFF;
        hud_will_down = 0;
        return;
    }
    bar_px = 0;
    aim(level);
}

void hud_will_lane(u8 cur) BANKED {
    static const u8 row[4] = {
        HUD_WILL_TIER, HUD_WILL_BAR_L, HUD_WILL_BAR_M, HUD_WILL_BAR_R
    };
    u8 level = player.will_level;
    u8 locked = 0, pips, glyph, style, key, glint, full, solid;
    if (level > 4) level = 4;
    full = level && level >= WILL_LEVEL_CAP;
    // The far call runs only while a lock is armed; will_maxfx_locked disarms
    // it on expiry.
    if (picsean_vortex_slow_charge && will_maxfx_locked()) locked = 1;
    // The lock ended with a tier stored: the digit's blink, without the
    // bank's solid bar, and the ting. Found here, so the far call is made
    // on that one beat only (the vortex's frames are full, #1965).
    if (locked) lock_seen = 1;
    else if (lock_seen) {
        lock_seen = 0;
        if (level) {
            pop = WILL_POP - WILL_FLASH;
            hud_will_ready_ting();
        }
    }

    // Waygear can raise the cap while the gauge is full.
    if (level != seen_level || full != was_full) {
        was_full = full;
        if (seen_level != 0xFF && level != seen_level) {
            pop = level > seen_level ? WILL_POP : 0;
            glint_t = hop_t = 0;
        }
        seen_level = level;
        restart(level, full);
    }
    if (cur < hud_will_down) restart(level, full);
    while (cur >= hud_will_up && bar_px < HUD_BAR_STEPS) {
        bar_px++;
        aim(level);
    }
    // A cap that rose since the last look is a cap-up. A notice or power-up
    // over the lane keeps this from running, so blinks and strobes wait.
    pips = player.maxwill_level;
    if (pips > MAXWILL_MAX) pips = MAXWILL_MAX;
    if (pips != pips_seen) {
        if (pips_seen != 0xFF && pips > pips_seen) pip_flash = WILL_PIP_FLASH;
        pips_seen = pips;
    }
    if (pip_flash) {
        --pip_flash;
        if (pip_flash & 4) --pips;
    }

    style = TIER_PLAIN;
    glint = HUD_BAR_NO_GLINT;
    solid = 0;
    if (pop) {
        --pop;
        if (pop >= WILL_POP - WILL_FLASH) solid = HUD_BAR_SOLID;
        if (solid || (pop & 2)) style = TIER_INVERT;
    } else {
        // The words take the whole lane, so they wait until the gauge is
        // full and has nothing left to show. A MAX already fired needs none.
        if (hud_will_hint_owed && !locked && (full || !level)) {
            hud_will_hint_owed = 0;
            if (level) {
                hud_show_hint(NW_MAXA);
                return;
            }
        }
        if (level && !locked) {
            if (++glint_t >= glint_period[level]) glint_t = 0;
            // Three pixels a beat: at most two cells per step.
            if (glint_t < 8) glint = (u8)(glint_t * 3);
            ++hop_t;
            if (hop_t & hop_bit[level]) style = TIER_HOP;
        }
    }

    glyph = locked ? HUD_WILL_LOCKED : level;
    if (glyph != hud_will_pal) hud_will_palette(glyph);
    if (locked) style = TIER_PLAIN;
    key = (u8)((style << 6) | (glyph << 3) | pips);
    if (key != tile_key || hud_will_stale) {
        tile_key = key;
        hud_will_tile(glyph, pips, style);
    }
    // Solid is one picture whatever the fill: hold the fill still under it.
    draw_bar(solid ? HUD_BAR_STEPS : bar_px, glint,
             solid ? solid : locked ? HUD_BAR_LOCKED : 0);
    hud_will_rest = locked && !pop && !pip_flash;
    if (hud_will_stale) {
        hud_will_stale = 0;
        VBK_REG = 0;
        set_win_tiles(12, 0, 4, 1, row);
    }
}

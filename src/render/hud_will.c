#pragma bank 21

// The Will lane (window columns 12..15): the stored-tier digit with its
// mastery pips, then a 21-step fill bar (#1683, #1740).
//
// Every state is a shape first, because the BG-tile Colossi and Hexa own BG
// palette 5 (this lane's). Whatever palette is there, color 3 is the bright
// ink (digit, fill), color 2 the dark trough, color 1 the frame and glint.
// Outside those arenas the palette also climbs with the tier: violet, pink,
// orange, gold, mint.
//
//   charging   the fill eases one pixel per beat behind a lit leading edge
//   a bank     the whole lane strobes between a solid block and a full bar,
//              the digit inverts with it (WILL_POP beats)
//   stored     a glint runs along the fill and the digit hops, both faster
//              per tier
//   MAX lock   a padlock replaces the digit and the trough empties
//
// Runs on every second room tick (a beat, hud.c): it is on in every fight, and
// Briar Crown's room has no frames to spare. A cell is uploaded only when its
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

// Charge per bar pixel, 8.8 fixed: ceil(256 * WILL_NEXT_MAX / HUD_BAR_STEPS).
static const u16 bar_step[4] = { 1098, 1463, 1829, 2195 };
// Beats between glints and the digit's hop bit, by tier.
static const u8 glint_period[5] = { 0, 48, 32, 24, 16 };
static const u8 hop_bit[5] = { 0, 16, 8, 8, 4 };
#define WILL_POP    14     // strobe: 2 beats solid, 2 beats full bar
#define WILL_PIP_FLASH 24  // a new pip blinks 4 beats on, 4 off
#define WILL_DRAIN  5      // pixels per beat when charge is lost

u8 hud_will_rest;
u8 hud_will_stale;         // the lane's cells or tiles may be someone else's
u8 hud_will_hint_owed;     // say A MAX when the first bank's strobe ends
static u8 seen_level;      // 0xFF: adopt the next one without a strobe
static u8 pips_seen;       // 0xFF: adopt without a blink
static u8 pip_flash;
static u8 tile_key;
static u8 bar_px;          // fill shown, 0..HUD_BAR_STEPS
static u8 px_up, px_down;
static u8 was_full;
static u8 pop;
static u8 glint_t, hop_t;
static u8 bar_drawn[3];    // fill, glint and look now on the glass

static void draw_bar(u8 fill, u8 glint, u8 look) {
    if (!hud_will_stale && fill == bar_drawn[0] && glint == bar_drawn[1]
        && look == bar_drawn[2]) return;
    hud_will_bar(fill, glint, look,
                 hud_will_stale || ((look ^ bar_drawn[2]) & HUD_BAR_SOLID));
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
// one fill and level, so a tick that moves nothing costs two compares.
static void aim(u8 level, u8 full) {
    u16 step;
    if (full) {
        px_up = bar_px < HUD_BAR_STEPS ? 0 : 0xFF;
        px_down = 0;
        return;
    }
    step = bar_step[level];
    px_up = bar_px < HUD_BAR_STEPS
        ? (u8)(((u16)((u8)(bar_px + 1) * step) + 255u) >> 8) : 0xFF;
    px_down = (u8)(((u16)(bar_px * step) + 255u) >> 8);
}

// Move the fill toward the charge: up a pixel, down WILL_DRAIN.
static u8 ease(u8 cur, u8 level, u8 full) {
    u8 k;
    if (cur >= px_up) {
        if (px_up == 0xFF) return 0;
        bar_px++;
        aim(level, full);
        return 1;
    }
    for (k = 0; k < WILL_DRAIN && cur < px_down; ++k) {
        bar_px--;
        aim(level, full);
    }
    return k;
}

void hud_will_lane(u8 cur) BANKED {
    static const u8 row[4] = {
        HUD_WILL_TIER, HUD_WILL_BAR_L, HUD_WILL_BAR_M, HUD_WILL_BAR_R
    };
    u8 level = player.will_level;
    u8 locked = 0, pips, glyph, style, key, glint, full;
    if (level > 4) level = 4;
    full = level && level >= WILL_LEVEL_CAP;
    // The far call runs only while a lock is armed; will_maxfx_locked disarms
    // it on expiry.
    if (picsean_vortex_slow_charge && will_maxfx_locked()) locked = 1;

    // Waygear can raise the cap while the gauge is full.
    if (level != seen_level || full != was_full) {
        was_full = full;
        if (seen_level == 0xFF) {
            bar_px = 0;
            aim(level, full);
            while (ease(cur, level, full)) ;
        } else if (level != seen_level) {
            pop = 0;
            if (level > seen_level) pop = WILL_POP;
            // Spent: empty at once. Whatever spent it (a MAX) needs the frame
            // more than a drain does.
            else bar_px = 0;
            glint_t = hop_t = 0;
        }
        seen_level = level;
        aim(level, full);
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
    if (pop) {
        --pop;
        if (!pop) {
            bar_px = full ? HUD_BAR_STEPS : 0;
            aim(level, full);
            if (hud_will_hint_owed) {
                hud_will_hint_owed = 0;
                if (level) {
                    hud_show_hint(NW_MAXA);
                    return;
                }
            }
        } else if (pop & 2) style = TIER_INVERT;
    } else {
        ease(cur, level, full);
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
    if (key != tile_key) {
        tile_key = key;
        hud_will_tile(glyph, pips, style);
    }
    draw_bar(pop ? HUD_BAR_STEPS : bar_px, glint,
             locked ? HUD_BAR_LOCKED
                    : style == TIER_INVERT ? HUD_BAR_SOLID : 0);
    hud_will_rest = locked && !pop && !pip_flash;
    if (hud_will_stale) {
        hud_will_stale = 0;
        VBK_REG = 0;
        set_win_tiles(12, 0, 4, 1, row);
    }
}

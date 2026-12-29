#pragma bank 63

// The HUD in a room whose boss wears its palettes (spec 2026-12-26).
//
// The magic digits live on BG palette 6 and the Will lane and most notices on
// 5. A BG-tile Colossus takes both for its body, whose colour 0 is the arena
// floor: the HUD then stood on floor-coloured boxes in the body's colours,
// and each magic change or notice painted the body in the HUD's for up to
// eight ticks (Briar Crown's hedge, on 6 alone, for up to 32).
//
// So once a slot is lent the HUD leaves it alone until the next room
// (hud_lent_back) and
// draws those cells on its own palette 7, always on black, with the tiles
// inked in the colour that says it: steel for magic, gold for Will, a full
// meter and the notices that had a palette of their own.

#include <gb/gb.h>
#include <gb/cgb.h>

#include "core/types.h"
#include "game/magic.h"
#include "game/player.h"
#include "game/powerup.h"
#include "render/hud.h"
#include "render/palette.h"
#include "render/tiles.h"

#define INK_STEEL 1
#define INK_GOLD  2

u8 hud_lent;
u8 hud_lent_room;                        // magic_room_serial they are lent in
u8 hud_live;

// MP variant of the HUD palette: colour 3 is magic blue. A full meter is also
// the readiness condition for the shared A/B Spirit Convergence chord, so it
// brightens to an icy white.
static const u16 mp_palette[2][4] = {
    { BGR555(0, 0, 0), HUD_MP_PAL_1, BGR555(31, 20, 6), BGR555( 8, 22, 31) },
    { BGR555(0, 0, 0), HUD_MP_PAL_1, BGR555(31, 20, 6), BGR555(24, 31, 31) },
};

// Copy bank-0 window tile `src` to `dst` (VRAM bank `bank`) with its bright
// ink, colour 3, turned into `ink`. The other colours stay.
static void ink_tile(u8 src, u8 dst, u8 bank, u8 ink) {
    u8 buf[16];
    u8 i, both;
    VBK_REG = 0;
    get_bkg_data(src, 1, buf);
    for (i = 0; i < 16; i += 2) {
        both = (u8)~(buf[i] & buf[(u8)(i + 1u)]);
        if (ink == INK_STEEL) buf[(u8)(i + 1u)] &= both;
        else buf[i] &= both;
    }
    VBK_REG = bank;
    set_bkg_data(dst, 1, buf);
    VBK_REG = 0;
}

// Which slots a boss has taken by now; 1 if any is new. A body's colour 0 is
// the floor, never black. Briar Crown's hedge has a black one, but not the
// magic's second colour. Hexa's sanctum locks its slots.
static u8 note(void) {
    u8 lent = hud_lent;
    if (!hud_live) return 0;
    if (palette_bg_shadow[5][0]) lent |= HUD_LENT_WILL;
    if (palette_bg_shadow[6][1] != HUD_MP_PAL_1) lent |= HUD_LENT_MP;
    if (palette_bg_lock & 0x60) lent |= HUD_LENT_BOTH | HUD_LENT_LOCK;
    if (lent == hud_lent) return 0;
    hud_lent = lent;
    hud_lent_room = magic_room_serial;
    hud_lane_palette = 0xFF;             // the lane's cells are drawn again
    hud_will_stale = 1;
    hud_notice_redraw();
    return 1;
}

void hud_redraw_mp(void) BANKED {
    // MP as digits (cols 8-9), left-aligned: a one-digit MP leaves col 9
    // blank so it never runs into the weapon box or a notice word (#740: the
    // HUD read "8FREEMP").
    u8 row[2], attr[2];
    u8 m = player.mp, full = player.mp_max && player.mp >= player.mp_max;
    if (!hud_live) return;
    // room_enter redraws the HUD once the room is painted: look first, or the
    // magic's colours go back on the body.
    note();
    if (m > 99) m = 99;
    if (m >= 10) {
        row[0] = (u8)(HUD_DIGIT_0 + (m / 10));
        row[1] = (u8)(HUD_DIGIT_0 + (m % 10));
    } else {
        row[0] = (u8)(HUD_DIGIT_0 + m);
        row[1] = HUD_BLANK;
    }
    attr[0] = attr[1] = 6;
    if (hud_lent & HUD_LENT_MP) {
        u8 ink = full ? INK_GOLD : INK_STEEL;
        // Hexa's coils use 49 and 50; her sanctum shows no plain floor.
        u8 to = (hud_lent & HUD_LENT_LOCK) ? BGT_FLOOR : HUD_MP_LENT;
        ink_tile(row[0], to, 0, ink);
        row[0] = to;
        if (row[1] != HUD_BLANK) {
            ink_tile(row[1], (u8)(to + 1u), 0, ink);
            row[1] = (u8)(to + 1u);
        }
        attr[0] = attr[1] = 7;
    } else {
        palette_bg_load(6, mp_palette[full]);
    }
    VBK_REG = 1;
    set_win_tiles(8, 0, 2, 1, attr);
    VBK_REG = 0;
    set_win_tiles(8, 0, 2, 1, row);
}

void hud_lent_check(void) BANKED {
    if (note()) hud_redraw_mp();
}

// A new room: both slots are the HUD's until a body is painted.
void hud_lent_reset(void) BANKED {
    hud_lent = 0;
    hud_live = 1;                        // hud_init, its tiles just loaded
    palette_bg_load(6, mp_palette[0]);
}

// #1972: the hero left the arena. A walk or a gate into the next room does not
// pass hud_init, and the magic stayed steel, the notices and the Will lane in
// their boss-room look, through the Riftwild and into the next dungeon. Not
// sooner: a fallen boss's body wears both slots in its own arena.
void hud_lent_back(void) BANKED {
    if (!hud_live) return;
    hud_lent_reset();
    hud_will_palette_reset();
    hud_lane_palette = 0xFF;             // every cell of theirs again
    hud_will_stale = 1;
    hud_notice_redraw();
    hud_redraw_mp();
}

// The floor changed shade (the light coming up on the way in, a darkness, an
// omen, a Will wash) and a Colossus's see-through colour is the floor's: the
// bodies load it every eight ticks, and until then stood in a box.
void hud_lent_floor(void) BANKED {
    u16 c = palette_bg_shadow[BGPAL_FLOOR][2];
    u8 s;
    for (s = 5; s < 7; ++s) {
        if (s == 6 && !(hud_lent & HUD_LENT_MP)) break;
        palette_bg_shadow[s][0] = c;
        if (palette_veil) continue;
        // Colour 0 alone: a hit flash holds 1..3 white (boss_flash.c). Each
        // byte waits for STAT, as palette.c's load_to_pal_safe.
        rBCPS = (u8)(0x80 | (s << 3));
        __critical {
            while ((LCDC_REG & LCDCF_ON) && (STAT_REG & STATF_BUSY))
                ;
            rBCPD = (u8)c;
        }
        __critical {
            while ((LCDC_REG & LCDCF_ON) && (STAT_REG & STATF_BUSY))
                ;
            rBCPD = (u8)(c >> 8);
        }
    }
}

// A notice's six cells (cols 10..15). On a lent slot a cell takes palette 7
// and an inked copy of its glyph, in the tile of the B box or Will cell it
// covers: those are redrawn when the notice goes.
void hud_notice_put(u8 *row, u8 *attrs) BANKED {
    static const u8 under[6] = {
        HUD_B_LETTER, HUD_B_ICON,
        HUD_WILL_TIER, HUD_WILL_BAR_L, HUD_WILL_BAR_M, HUD_WILL_BAR_R
    };
    u8 i, ink, bank;
    if (!hud_live) return;
    for (i = 0; i < 6; ++i) {
        ink = 0;
        if (attrs[i] == 5 && (hud_lent & HUD_LENT_WILL)) ink = INK_GOLD;
        if (attrs[i] == 6 && (hud_lent & HUD_LENT_MP)) ink = INK_STEEL;
        if (!ink) continue;
        attrs[i] = 7;
        if (row[i] == HUD_BLANK) continue;
        bank = i < 2;
        ink_tile(row[i], under[i], bank, ink);
        row[i] = under[i];
        if (bank) attrs[i] = HUD_B_ATTR;
        powerup_pips_loaded = 0xFF;        // the last cell shares its tile
    }
    VBK_REG = 0; set_win_tiles(10, 0, 6, 1, row);
    VBK_REG = 1; set_win_tiles(10, 0, 6, 1, attrs);
    VBK_REG = 0;
}

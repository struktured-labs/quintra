#pragma bank 8

#include <gb/gb.h>
#include <gb/cgb.h>

#include "core/types.h"
#include "game/curse.h"
#include "game/player.h"
#include "game/room.h"
#include "game/run_state.h"
#include "game/will.h"
#include "render/hud.h"
#include "game/powerup.h"
#include "render/palette.h"
#include "render/tiles.h"
#include "render/tiles.h"

// HUD palette — bright accent (red hearts, gold coin) on dark BG
static const u16 hud_palette[4] = {
    BGR555( 0,  0,  0),    // 0: transparent / dark BG
    BGR555(10, 14, 20),    // 1: outline gray-blue
    BGR555(31, 20,  6),    // 2: coin gold
    BGR555(31,  6,  8),    // 3: heart red
};
u8 hud_heart_force;
static u8 heart_phase = 0xFF;

static void write_heart_phase(u8 phase) {
    u16 pal[4];
    u8 i;
    if (hud_heart_force) {
        hud_heart_force = 0;
        heart_phase = 0xFF;
    }
    if (phase == heart_phase) return;
    heart_phase = phase;
    for (i = 0; i < 4; ++i) pal[i] = hud_palette[i];
    if (phase) pal[3] = BGR555(31, 26, 24);
    palette_bg_load(7, pal);
}

// MP variant: same tiles, color 3 flips to magic blue. Assigned to the
// MP digit columns via per-tile attributes — no extra tile data needed.
static const u16 hud_palette_mp[4] = {
    BGR555( 0,  0,  0),
    BGR555(10, 14, 20),
    BGR555(31, 20,  6),
    BGR555( 8, 22, 31),    // 3: MP blue
};

// A full meter is also the readiness condition for the shared A/B Spirit
// Convergence chord. Brighten only the existing MP digits so the HUD teaches
// "charged" without consuming another tile lane or flashing the whole frame.
static const u16 hud_palette_mp_full[4] = {
    BGR555( 0,  0,  0),
    BGR555(10, 14, 20),
    BGR555(31, 20,  6),
    BGR555(24, 31, 31),    // 3: icy-white, ready to ascend
};

// Will is a spirit resource, not health or danger. Give its shared four-tile
// lane an independent violet palette so the charge bar cannot be mistaken for
// the red boss/heart language. Full restraint blooms toward pale lavender.
static const u16 hud_palette_will[4] = {
    BGR555( 0,  0,  0),
    BGR555( 9,  5, 14),    // 1: dark violet empty-bar outline
    BGR555(18,  8, 24),
    BGR555(24,  8, 31),    // 3: charged Will purple
};
static const u16 hud_palette_will_full[4] = {
    BGR555( 0,  0,  0),
    BGR555( 9,  5, 14),
    BGR555(24, 12, 29),
    BGR555(31, 23, 31),    // 3: pale lavender MAX-ready cue
};

// Shops call hud_show_offer every frame while the hero is nearby. Cache the
// rendered price so this context hint costs no repeated VRAM traffic.
static u8 offer_price = 0xFF;
static u8 offer_ware = 0xFF;
static u8 loot_seconds = 0xFF;
static u8 lane_palette = 0xFF;
static u8 will_full_palette = 0xFF;
static u8 will_cached_level = 0xFF;
static u8 will_cached_segs = 0xFF;
static u8 will_thresh_1;
static u8 will_thresh_2;
static u8 hud_hp_seen;
extern u8 hud_notice_ticks;
void hud_notice_reset(void) BANKED;
void hud_notice_load_glyphs(void) BANKED;

static void hud_set_lane_palette(u8 palette) {
    u8 attrs[4];
    u8 i;
    if (lane_palette == palette) return;
    for (i = 0; i < 4; ++i) attrs[i] = palette;
    VBK_REG = 1;
    set_win_tiles(12, 0, 4, 1, attrs);
    VBK_REG = 0;
    lane_palette = palette;
}

// 1-row HUD layout (20 tiles wide):
//
//   col:  0.......7 8 9 10 11 12.....15 16 17 18 19
//        [hearts ×8][MP] [B+icon] [boss×4] [$] [coins]

void hud_init(void) BANKED {
    tiles_load_hud();
    hud_notice_load_glyphs();
    // Place HUD on BG palette slot 7 (won't collide with room pal 0);
    // slot 6 is the blue MP variant for the MP digit columns.
    palette_bg_load(7, hud_palette);
    heart_phase = 0;
    palette_bg_load(6, hud_palette_mp);
    palette_bg_load(5, hud_palette_will);
    lane_palette = 5;
    will_full_palette = 0;
    will_cached_level = 0xFF;
    will_cached_segs = 0xFF;
    loot_seconds = 0xFF;
    hud_hp_seen = player.hp;
    hud_notice_reset();

    // Fill all 20 WIN tiles with blank, then set palette attribute = 7
    // (except the MP columns 8-9, which take the blue palette 6)
    {
        u8 row[20];
        u8 attr[20];
        u8 i;
        for (i = 0; i < 20; ++i) { row[i] = HUD_BLANK; attr[i] = 0x07; }
        attr[8] = attr[9] = 0x06;
        attr[12] = attr[13] = attr[14] = attr[15] = 0x05;
        VBK_REG = 0; set_win_tiles(0, 0, 20, 1, row);
        VBK_REG = 1; set_win_tiles(0, 0, 20, 1, attr);
        VBK_REG = 0;
    }

    // Bottom-strip HUD: the GB window extends to the bottom-right of the
    // frame from wherever it starts, so a top-row HUD would occlude the
    // whole playfield (the Phase-6..13 "blank room" bug). WY=136 shows
    // only the last 8 scanlines. WX=7 = window x=0.
    WY_REG = 136;
    WX_REG = 7;
    LCDC_REG |= 0x40;   // WIN map = 0x9C00 (match set_win_tiles target)

    hud_redraw_all();
}

void hud_show(void) BANKED { SHOW_WIN; }
void hud_hide(void) BANKED { HIDE_WIN; }

void hud_redraw_hp(void) BANKED {
    u8 row[HUD_MAX_HEARTS];
    u8 hearts_total = player.hp_max;     // half-hearts
    u8 hearts_filled = player.hp;
    u8 i;

    if (player.hp < hud_hp_seen) {
        room_hurt_pose_ticks = 12;
        room_player_pose_locked = 1;
        room_player_pose_base = SPR_CLASS_HURT_BASE;
    }
    hud_hp_seen = player.hp;
    if (player.hp == 0 || player.hp > 2) {
        hud_heart_force = 1;
        write_heart_phase(0);
    }

    // An odd maximum (Vespine starts on 13 half-hearts) ends in a half
    // container. At full health that last heart is drawn whole, so the HUD
    // shows a missing heart exactly when a heart pickup would heal (#255).
    if (hearts_filled >= hearts_total)
        hearts_filled = (u8)(hearts_total + 1);
    for (i = 0; i < HUD_MAX_HEARTS; ++i) {
        // Half-hearts below this slot. Compare against this one value:
        // SDCC 4.5.1 folded the old separate "1 + i * 2" half threshold
        // into "(2 + i * 2) + 1", so a half heart never drew and every odd
        // HP showed one half-heart less than the hero really had.
        u8 below = (u8)(i << 1);
        if (below >= hearts_total) {
            row[i] = HUD_BLANK;             // no heart slot for this class
        } else if (hearts_filled <= below) {
            row[i] = HUD_HEART_EMPTY;
        } else if ((u8)(hearts_filled - below) == 1) {
            row[i] = HUD_HEART_HALF;
        } else {
            row[i] = HUD_HEART_FULL;
        }
    }
    VBK_REG = 0;
    set_win_tiles(0, 0, HUD_MAX_HEARTS, 1, row);
}

void hud_redraw_coins(void) BANKED {
    u8 row[4];
    u16 c = player.coins;
    if (c > COIN_CAP) c = COIN_CAP;
    row[0] = HUD_COIN;
    row[1] = (u8)(HUD_DIGIT_0 + (c / 100));
    row[2] = (u8)(HUD_DIGIT_0 + ((c / 10) % 10));
    row[3] = (u8)(HUD_DIGIT_0 + (c % 10));
    VBK_REG = 0;
    set_win_tiles(16, 0, 4, 1, row);
}

void hud_redraw_mp(void) BANKED {
    // MP as blue digits (cols 8-9), right-aligned; hidden for MP-less state
    u8 row[2];
    u8 m = player.mp;
    if (m > 99) m = 99;
    row[0] = (m >= 10) ? (u8)(HUD_DIGIT_0 + (m / 10)) : HUD_BLANK;
    row[1] = (u8)(HUD_DIGIT_0 + (m % 10));
    VBK_REG = 0;
    set_win_tiles(8, 0, 2, 1, row);
    palette_bg_load(6, (player.mp_max && player.mp >= player.mp_max)
        ? hud_palette_mp_full : hud_palette_mp);
}

void hud_redraw_depth(void) BANKED {
    // Cols 10-11 show the equipped B item (letter + icon). Hunger still
    // takes this slot so "hearts cannot heal" never feels like a bug.
    // Notices cover the box and this redraw restores it when they expire.
    // Room depth remains on the Pack.
    u8 row[2];
    u8 box_attr = 7;
    if (hud_notice_ticks) return;
    if (player.curse_flags & CURSE_HUNGER) {
        u8 d = player.curse_rooms;
        if (d > 9) d = 9;
        row[0] = BGT_AREA_H;
        row[1] = (u8)(HUD_DIGIT_0 + d);
    } else {
        tiles_load_hud_b_icon(player.active_item);
        row[0] = HUD_B_LETTER;
        row[1] = HUD_B_ICON;
        box_attr = HUD_B_ATTR;   // the B box tiles live in VRAM bank 1
    }
    // Notices can paint cols 10-15 on a temporary palette. Restore pal 7
    // here; hud_set_lane_palette only covers the 12-15 lane.
    {
        u8 attr[2];
        attr[0] = attr[1] = box_attr;
        VBK_REG = 1;
        set_win_tiles(10, 0, 2, 1, attr);
        VBK_REG = 0;
    }
    set_win_tiles(10, 0, 2, 1, row);
}

void hud_show_offer(u8 ware, u8 price) BANKED {
    u8 row[4];
    u8 icon;
    if (hud_notice_ticks) return;
    if (lane_palette != 7) hud_set_lane_palette(7);
    if (price == offer_price && ware == offer_ware) return;
    offer_price = price;
    offer_ware = ware;
    // Stock prices are deliberately two-digit (5..40), leaving one HUD cell
    // for a semantic icon. The nearby heart/orb already shows physical art;
    // this tells the player what the purchase does before contact.
    switch (ware) {
        case 0:  icon = HUD_OFFER_HEAL;  break; // WARE_HEART
        case 2:  icon = HUD_OFFER_VITAL; break; // WARE_BIG
        case 3:  icon = HUD_OFFER_FORGE; break; // WARE_FORGE
        case 4:  icon = HUD_OFFER_RUNE;  break; // WARE_RUNE
        case 5:  icon = HUD_OFFER_SURGE; break; // WARE_SURGE
        case 6:  icon = HUD_OFFER_VAMP;  break; // WARE_VAMP
        case 7:  icon = HUD_OFFER_CHART; break; // WARE_CHART
        case 8:  icon = HUD_OFFER_WEAPON; break; // WARE_WEAPON
        case 9:  icon = HUD_OFFER_FORGE; break; // WARE_GLASS: edge pact
        case 10: icon = HUD_OFFER_VITAL; break; // WARE_PHOENIX: second life
        case 11: icon = HUD_OFFER_SURGE; break; // WARE_ASCEND: charged burst
        case 12: icon = HUD_OFFER_RUNE;  break; // WARE_ECHO: split prism
        case 13: icon = HUD_OFFER_BOUNCE; break; // WARE_RICOCHET
        case 14: icon = HUD_OFFER_THORN;  break; // WARE_THORN
        case 15: icon = HUD_OFFER_DRUM;   break; // WARE_DRUM
        case 16: icon = HUD_OFFER_FLASK;  break; // WARE_FLASK
        case 17: icon = HUD_OFFER_THORN;  break; // WARE_BLAST: area burst
        case 18: icon = HUD_OFFER_BOUNCE; break; // WARE_BOOMERANG
        case 22: icon = HUD_OFFER_HEAL;  break; // WARE_ANTIDOTE: cure
        default: icon = HUD_OFFER_RELIC; break; // WARE_ITEM / future relics
    }
    row[0] = icon;
    row[1] = HUD_COIN;
    row[2] = (price >= 10) ? (u8)(HUD_DIGIT_0 + price / 10) : HUD_BLANK;
    row[3] = (u8)(HUD_DIGIT_0 + price % 10);
    VBK_REG = 0;
    set_win_tiles(12, 0, 4, 1, row);
}

void hud_clear_offer(void) BANKED {
    static const u8 row[4] = { HUD_BLANK, HUD_BLANK, HUD_BLANK, HUD_BLANK };
    if (hud_notice_ticks || offer_price == 0xFF) return;
    offer_price = 0xFF;
    offer_ware = 0xFF;
    VBK_REG = 0;
    set_win_tiles(12, 0, 4, 1, row);
}

// Power-up lane: [icon][secs][secs][charges]. The custom per-cell palette
// marks lane_palette 0xFE so every other lane writer re-asserts its own.
// Uninitialised on purpose (no bank-0 initializer bytes): lane_palette starts
// at 0xFF, so the first call always draws.
static u8 pu_icon, pu_secs, pu_hits, pu_blink;
void hud_show_powerup(u8 icon, u8 secs, u8 hits, u8 blink) BANKED {
    u8 row[4];
    u8 attrs[4];
    if (hud_notice_ticks) return;
    if (secs > 99) secs = 99;
    if (lane_palette == 0xFE && icon == pu_icon && secs == pu_secs
        && hits == pu_hits && blink == pu_blink) return;
    pu_icon = icon; pu_secs = secs; pu_hits = hits; pu_blink = blink;
    row[0] = blink ? HUD_BLANK : icon;
    // Always write both second digits so "07" + charges cannot kern into "71".
    row[1] = (u8)(HUD_DIGIT_0 + secs / 10);
    row[2] = (u8)(HUD_DIGIT_0 + secs % 10);
    // Pip pixels are uploaded from bank 20 (powerup_hud) so this bank
    // stays above the 256-byte floor. Col 15 is never an Arabic numeral.
    row[3] = (hits == 0xFF) ? HUD_BLANK : HUD_AEGIS_PIPS;
    attrs[0] = attrs[1] = attrs[2] = 7;
    attrs[3] = 6;   // MP blue: charges never read as part of the seconds
    VBK_REG = 0; set_win_tiles(12, 0, 4, 1, row);
    VBK_REG = 1; set_win_tiles(12, 0, 4, 1, attrs);
    VBK_REG = 0;
    lane_palette = 0xFE;
}

void hud_powerup_release(void) BANKED {
    static const u8 row[4] = { HUD_BLANK, HUD_BLANK, HUD_BLANK, HUD_BLANK };
    pu_icon = pu_secs = pu_hits = pu_blink = 0xFF;
    lane_palette = 0xFF;
    will_cached_segs = 0xFF;
    if (hud_notice_ticks) return;
    VBK_REG = 0; set_win_tiles(12, 0, 4, 1, row);
}

void hud_show_loot_timer(u8 seconds) BANKED {
    u8 row[4];
    if (hud_notice_ticks) return;
    if (seconds > 99) seconds = 99;
    if (lane_palette != 7) hud_set_lane_palette(7);
    if (seconds == loot_seconds) return;
    loot_seconds = seconds;
    // A relic silhouette makes the digits unambiguously describe the vault
    // hoard rather than the run clock, room depth, or a status duration.
    row[0] = HUD_OFFER_RELIC;
    row[1] = HUD_BLANK;
    row[2] = seconds >= 10
        ? (u8)(HUD_DIGIT_0 + seconds / 10) : HUD_BLANK;
    row[3] = (u8)(HUD_DIGIT_0 + seconds % 10);
    VBK_REG = 0;
    set_win_tiles(12, 0, 4, 1, row);
}

void hud_clear_loot_timer(void) BANKED {
    static const u8 row[4] = { HUD_BLANK, HUD_BLANK, HUD_BLANK, HUD_BLANK };
    if (hud_notice_ticks || loot_seconds == 0xFF) return;
    loot_seconds = 0xFF;
    VBK_REG = 0;
    set_win_tiles(12, 0, 4, 1, row);
}

// 4 segments, each worth max/4 HP (rounded up). Cached so per-frame
// polling only writes VRAM when the segment count actually changes. File
// scope so a HUD notice that overwrote the lane can invalidate it.
static u8 boss_cached_segs = 0xFF;

void hud_redraw_boss(u8 cur, u8 max) BANKED {
    u8 segs, i;
    u8 row[4];
    if (hud_notice_ticks) return;

    if (max == 0) {
        segs = 0xFE;                     // sentinel: bar hidden
        if (segs == boss_cached_segs) return;
        for (i = 0; i < 4; ++i) row[i] = HUD_BLANK;
    } else {
        if (lane_palette != 7) hud_set_lane_palette(7);
        // ceil(cur * 4 / max) clamped to 4 is the count of k in 0..3 with
        // k * max < cur * 4 (and >= 1 whenever cur > 0). room_tick polls
        // this every frame; the old form paid a software divide each time.
        {
            u16 t = (u16)((u16)cur * 4), km = 0;
            segs = 0;
            for (i = 0; i < 4; ++i, km += max)
                if (km < t) segs++;
        }
        if (segs == boss_cached_segs) return;
        for (i = 0; i < 4; ++i) {
            row[i] = (i < segs) ? HUD_BAR_FULL : HUD_BAR_EMPTY;
        }
    }
    boss_cached_segs = segs;
    VBK_REG = 0;
    set_win_tiles(12, 0, 4, 1, row);
}

void hud_redraw_action_charge(u8 cur, u8 max) BANKED {
    u8 row[4];
    u8 segs, i;
    u8 level, full;
    if (hud_notice_ticks || max == 0) return;
    if (powerup_id) { powerup_hud(); return; }
    level = player.will_level;
    full = level >= WILL_LEVEL_CAP ? 1 : 0;
    // WILL_NEXT_MAX depends on the tier, not on the passed max. Segment
    // edges are ceil(k * max / 3), so a charge tick inside a segment does
    // not divide and does not rewrite the WINDOW.
    if (level != will_cached_level) {
        u8 next = WILL_NEXT_MAX;
        will_thresh_1 = (u8)(((u16)next + 2u) / 3u);
        will_thresh_2 = (u8)((((u16)next << 1) + 2u) / 3u);
        will_cached_level = level;
        will_cached_segs = 0xFF;
    }
    if (full) segs = 3;
    else if (cur >= will_thresh_2) segs = 2;
    else if (cur >= will_thresh_1) segs = 1;
    else segs = 0;
    // Shop, boss, and loot writers change lane_palette, so a matching
    // segment is only reusable while this lane still owns the Will palette.
    if (lane_palette == 5 && full == will_full_palette
        && segs == will_cached_segs) return;
    if (lane_palette != 5) hud_set_lane_palette(5);
    if (full != will_full_palette) {
        palette_bg_load(5,
            full ? hud_palette_will_full : hud_palette_will);
        will_full_palette = full;
    }
    will_cached_segs = segs;
    row[0] = HUD_DIGIT_0 + level;
    for (i = 0; i < 3; ++i)
        row[i + 1] = (i < segs) ? HUD_BAR_FULL : HUD_BAR_EMPTY;
    VBK_REG = 0;
    set_win_tiles(12, 0, 4, 1, row);
}

void hud_low_hp_pulse(u8 phase) BANKED {
    write_heart_phase(phase);
}

void hud_notice_restore_context(void) BANKED {
    // Context renderers cache their values. Invalidate those caches so the
    // boss/offer/timer beneath the temporary card returns on the next frame.
    offer_price = 0xFF;
    offer_ware = 0xFF;
    loot_seconds = 0xFF;
    lane_palette = 0xFF;
    will_cached_segs = 0xFF;
    // Only a drawn bar needs repainting. A hidden bar (0xFE) stays cached:
    // the notice clear already blanked the lane, and a hidden repaint would
    // wipe the shop offer that shares these columns.
    if (boss_cached_segs != 0xFE) boss_cached_segs = 0xFF;
    will_full_palette = player.will_level >= WILL_LEVEL_CAP ? 1 : 0;
    palette_bg_load(5, will_full_palette
        ? hud_palette_will_full : hud_palette_will);
    hud_redraw_depth();
}

void hud_redraw_all(void) BANKED {
    hud_redraw_hp();
    hud_redraw_mp();
    hud_redraw_coins();
    hud_redraw_depth();
    hud_redraw_boss(0, 0);   // hidden until a boss is polled alive
}

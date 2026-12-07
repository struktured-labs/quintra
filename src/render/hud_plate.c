#pragma bank 33
// (Mini)boss HP plate (#314): its own WINDOW row above the HUD, so the
// contextual lane (Will, shop offer, power-up) stays live during the fight.
//
// The window always runs from WY to the bottom of the frame, so showing the
// plate moves WY up one row: map row 0 becomes the plate and the HUD row is
// copied to map row 1 (hud_win_row). Every HUD writer targets hud_win_row.
// The plate covers only the room's bottom wall row; OBJ still draw above it.
// No OAM, no new tiles, no LCD interrupt, no palette-port reads.

#include <gb/gb.h>

#include "core/types.h"
#include "content.h"
#include "game/entity.h"
#include "render/hud.h"
#include "render/tiles.h"

#define PLATE_SEGS   16
#define PLATE_COL    2
#define PLATE_HIDDEN 0xFF
#define PLATE_ATTR   0x07   // HUD palette 7, VRAM bank 0, no BG priority

u8 hud_win_row;      // window map row the HUD lives on (hud_init: 0)
u8 hud_plate_segs;   // live plate segments; PLATE_HIDDEN (hud_init) = none
static u8 plate_max_seen;   // highest HP seen since the plate rose

// Copy one window map row (tiles, then attributes) with the usual non-busy
// STAT wait per access. GBDK's get_win_tiles would link into the full home
// bank, so this stays a local loop in the plate's own bank.
static void hud_copy_bank(volatile u8 *src, volatile u8 *dst) {
    u8 i, v;
    for (i = 0; i < 20; ++i) {
        while (STAT_REG & 2) ;
        v = src[i];
        while (STAT_REG & 2) ;
        dst[i] = v;
    }
}

static void hud_copy_row(u8 from, u8 to) {
    volatile u8 *src = (volatile u8 *)(0x9C00u + ((u16)from << 5));
    volatile u8 *dst = (volatile u8 *)(0x9C00u + ((u16)to << 5));
    VBK_REG = 0; hud_copy_bank(src, dst);
    VBK_REG = 1; hud_copy_bank(src, dst);
    VBK_REG = 0;
}

void hud_redraw_boss(u8 cur, u8 max) BANKED {
    u8 segs, i;
    u8 row[20];
    if (max == 0) {
        if (hud_plate_segs == PLATE_HIDDEN) return;
        hud_copy_row(1, 0);
        hud_win_row = 0;
        WY_REG = HUD_WY;
        hud_plate_segs = PLATE_HIDDEN;
        return;
    }
    if (cur > max) cur = max;
    // ceil(cur * 16 / max): a live body always shows at least one segment.
    segs = (u8)(((u16)cur * PLATE_SEGS + max - 1) / max);
    if (hud_plate_segs == PLATE_HIDDEN) {
        hud_copy_row(0, 1);
        hud_win_row = 1;
        for (i = 0; i < 20; ++i) row[i] = PLATE_ATTR;
        VBK_REG = 1; set_win_tiles(0, 0, 20, 1, row); VBK_REG = 0;
        WY_REG = (u8)(HUD_WY - 8);
    } else if (segs == hud_plate_segs) {
        return;
    }
    hud_plate_segs = segs;
    for (i = 0; i < 20; ++i) row[i] = HUD_BLANK;
    for (i = 0; i < PLATE_SEGS; ++i)
        row[PLATE_COL + i] = i < segs ? HUD_BAR_FULL : HUD_BAR_EMPTY;
    set_win_tiles(0, 0, 20, 1, row);
}

// Room poll: entities[slot] is the fight's (mini)boss. Sentinels and the
// hunt target remember their max HP in ai_data[6] from their first tick;
// the Bellwarden's AI owns its ai_data[6], so its plate uses the highest
// HP seen since the plate rose (full at room entry and after CONTINUE).
void hud_plate_body(u8 slot) BANKED {
    entity_t *e = &entities[slot];
    u8 max = e->ai_data[0] == ENEMY_DREAD_BELL ? 0 : e->ai_data[6];
    if (hud_plate_segs == PLATE_HIDDEN) plate_max_seen = 0;
    if (e->hp > plate_max_seen) plate_max_seen = e->hp;
    if (max == 0) max = plate_max_seen;
    hud_redraw_boss(e->hp, max);
}

// ---- Corvin raven sight: 4 segments in the contextual lane (cols 12..15).
// Moved here from hud.c (bank 8 floor). Cached: only writes on change.
extern u8 hud_notice_ticks;
extern u8 lane_palette;          // hud.c: palette the lane cells carry now
u8 hud_lane_bar_segs;            // hud_init: 0xFF (unknown); 0xFE = hidden

void hud_redraw_lane_bar(u8 cur, u8 max) BANKED {
    u8 segs, i;
    u8 row[4];
    if (hud_notice_ticks) return;
    if (max == 0) {
        segs = 0xFE;
        if (segs == hud_lane_bar_segs) return;
        for (i = 0; i < 4; ++i) row[i] = HUD_BLANK;
    } else {
        if (lane_palette != 7) {
            for (i = 0; i < 4; ++i) row[i] = 7;
            VBK_REG = 1; set_win_tiles(12, hud_win_row, 4, 1, row); VBK_REG = 0;
            lane_palette = 7;
        }
        // ceil(cur * 4 / max), clamped 1..4 while alive
        segs = (u8)(((u16)cur * 4 + max - 1) / max);
        if (segs > 4) segs = 4;
        if (cur && !segs) segs = 1;
        if (segs == hud_lane_bar_segs) return;
        for (i = 0; i < 4; ++i)
            row[i] = i < segs ? HUD_BAR_FULL : HUD_BAR_EMPTY;
    }
    hud_lane_bar_segs = segs;
    VBK_REG = 0;
    set_win_tiles(12, hud_win_row, 4, 1, row);
}

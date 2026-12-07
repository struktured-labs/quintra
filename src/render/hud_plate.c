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
#include "game/pickup.h"
#include "game/player.h"
#include "game/powerup.h"
#include "game/run_state.h"
#include "game/will.h"
#include "render/hud.h"
#include "render/tiles.h"

#define PLATE_SEGS   16
#define PLATE_COL    2
#define PLATE_HIDDEN 0xFF
#define PLATE_ATTR   0x07   // HUD palette 7, VRAM bank 0, no BG priority

u8 hud_win_row;      // window map row the HUD lives on (hud_init: 0)
u8 hud_plate_segs;   // live plate segments; PLATE_HIDDEN (hud_init) = none
static u8 plate_max_seen;   // highest HP seen for (plate_room, plate_slot)
static u8 plate_room, plate_slot;   // no initializer: home bank is full

// Copy one window map row (20 cells) in the current VRAM bank. Each cell
// waits for STAT mode 0/1, then reads and writes within the next few
// M-cycles: even a wait that exits on HBlank's last cycle finishes inside
// mode 2 (20 M-cycles), never mode 3. A C loop re-derived the pointers
// after the wait (~21 M-cycles, measured in the .asm) and could read 0xFF.
// GBDK's get_win_tiles would link into the full home bank instead.
// sdcccall(1): src in DE, dst in BC; caller-saved registers only.
static void hud_copy_bank(const u8 *src, u8 *dst) __naked {
    (void)src; (void)dst;
__asm
    ld h, b
    ld l, c
    ld b, #20
00001$:
    ldh a, (_STAT_REG + 0)
    and a, #0x02
    jr nz, 00001$
    ld a, (de)
    ld (hl+), a
    inc de
    dec b
    jr nz, 00001$
    ret
__endasm;
}

static void hud_copy_row(u8 from, u8 to) {
    const u8 *src = (const u8 *)(0x9C00u + ((u16)from << 5));
    u8 *dst = (u8 *)(0x9C00u + ((u16)to << 5));
    VBK_REG = 0; hud_copy_bank(src, dst);
    VBK_REG = 1; hud_copy_bank(src, dst);
    VBK_REG = 0;
}

static void plate_draw(u8 cur, u8 max) {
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

void hud_redraw_boss(u8 cur, u8 max) BANKED { plate_draw(cur, max); }

// Room poll: entities[slot] is the fight's (mini)boss. Sentinels and the
// hunt target remember their max HP in ai_data[6] from their first tick;
// the Bellwarden's AI owns its ai_data[6], so its plate uses the highest
// HP seen for this room and slot. Keyed to the body, not to the plate:
// a Pack / map / dialog resume re-runs hud_init but keeps the hurt body.
static void plate_body(u8 slot) {
    entity_t *e = &entities[slot];
    u8 max = e->ai_data[0] == ENEMY_DREAD_BELL ? 0 : e->ai_data[6];
    if (slot != plate_slot || run_state.room_counter != plate_room) {
        plate_slot = slot;
        plate_room = run_state.room_counter;
        plate_max_seen = 0;
    }
    if (e->hp > plate_max_seen) plate_max_seen = e->hp;
    if (max == 0) max = plate_max_seen;
    plate_draw(e->hp, max);   // near call: this runs every boss frame
}

// ---- Corvin raven sight: 4 segments in the contextual lane (cols 12..15).
// Moved here from hud.c (bank 8 floor). Cached: only writes on change.
extern u8 hud_notice_ticks;
u8 hud_lane_bar_segs;            // hud_init: 0xFF (unknown); 0xFE = hidden

static void lane_bar_draw(u8 cur, u8 max) {
    u8 segs, i;
    u8 row[4];
    if (hud_notice_ticks) return;
    if (max == 0) {
        // Blank only a bar this function drew (0..4). 0xFF means hud_init,
        // a notice or a power-up already cleared the lane and another owner
        // may have redrawn it since: blanking then would erase a cached
        // shop offer that never comes back.
        if (hud_lane_bar_segs >= 0xFE) { hud_lane_bar_segs = 0xFE; return; }
        segs = 0xFE;
        hud_lane_palette = 0xFF;   // the Will / offer writers re-assert
        for (i = 0; i < 4; ++i) row[i] = HUD_BLANK;
    } else {
        if (hud_lane_palette != 7) {
            for (i = 0; i < 4; ++i) row[i] = 7;
            VBK_REG = 1; set_win_tiles(12, hud_win_row, 4, 1, row); VBK_REG = 0;
            hud_lane_palette = 7;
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

void hud_redraw_lane_bar(u8 cur, u8 max) BANKED { lane_bar_draw(cur, max); }

// ---- The room's per-frame HUD poll (room.c, bank 1 floor) ----------------
// found: a (mini)boss entity slot, HUD_POLL_NONE, or HUD_POLL_RAVEN (raven
// sight already drew the lane). shop: bit 0 = room sells wares, bit 1 = an
// offer is showing. Returns the new offer-visible flag. One banked call a
// frame; the Will lane redraws only when its inputs changed.
u8 hud_poll(u8 found, u8 shop) BANKED {
    u8 ware, price;
    u8 vis = (u8)(shop >> 1);
    if (found < MAX_ENTITIES) plate_body(found);
    else if (hud_plate_segs != PLATE_HIDDEN) plate_draw(0, 0);
    if (found == HUD_POLL_RAVEN) return vis;
    if (hud_lane_bar_segs != 0xFE) lane_bar_draw(0, 0);
    if ((shop & 1) && pickup_nearby_shop_offer(&ware, &price)) {
        hud_show_offer(ware, price);
        vis = 1;
    } else if (vis) {
        hud_clear_offer();
        vis = 0;
    }
    // Otherwise the lane is the shared Will meter (full = the next A edge
    // is that weapon's MAX). Shop offers outrank power-ups and Will.
    if (!vis && (powerup_id || hud_lane_palette != 5
            || player.will_charge != hud_will_seen_charge
            || player.will_level != hud_will_seen_level))
        hud_redraw_action_charge(player.will_charge, WILL_MAX);
    return vis;
}

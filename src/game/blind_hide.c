#pragma bank 43   /* pinned: banks 1-31 are full (CLAUDE.md); out of home (#1294 budget) */
// #1294: Blind's hide pass, moved out of bank 0 so the always-mapped bank
// keeps its 384-byte reserve (scripts/report_budget.py). See blind_hide.h.

#include <gb/gb.h>

#include "core/types.h"
#include "content.h"
#include "game/blind_hide.h"
#include "game/entity.h"
#include "game/rare_enemy.h"
#include "render/large_boss.h"
#include "game/status.h"

// #1294, see game/blind_hide.h. Per-slot noise: a fixed shuffle, XORed with
// the seed so each Blind picks a different half.
static const u8 blind_noise[32] = {
    0x6B, 0x1E, 0xD4, 0x83, 0x3A, 0xF7, 0x52, 0x09,
    0xC8, 0x95, 0x2F, 0x70, 0xE6, 0x4D, 0xB1, 0x18,
    0x87, 0x5C, 0x23, 0xFA, 0x41, 0x9E, 0x0D, 0xB6,
    0x34, 0xEB, 0x76, 0xA9, 0x12, 0xCF, 0x58, 0x8D,
};

// entity_draw_run.c compares player_status_kind with a literal 5.
typedef char blind_kind_is_5[(QSTATUS_BLIND == 5) ? 1 : -1];

static u8 blind_slot_hidden(u8 slot) {
    const entity_t *e = &entities[slot];
    u8 hs = (u8)(blind_noise[slot & 31] ^ player_status_aux);
    u8 t = (u8)(entity_anim_counter + hs);
    u8 start;
    if (slot == large_boss_index) return 0;
    // Boss-class: a champion, or the Stone Sentinel (Colossus, room-3 and
    // late Wardens) or the Stage Reaper. Not ai_data[3] bit 0: that means
    // "giant" only on a Sentinel, and other AIs use the byte for their own
    // state (a Blue Crawler sets it).
    if ((e->flags & (EF_ELITE | EF_ALPHA | EF_RARE))
        || e->ai_data[0] == ENEMY_STONE_SENTINEL
        || e->ai_data[0] == ENEMY_STAGE_REAPER)
        return (u8)((t & 31) < 3);
    if (!(hs & 1)) return 0;            // the half that stays in view
    // One wink per 64-frame cycle at a start that moves each cycle, so the
    // gap between winks runs 33-95 frames; it lasts 4-7 frames.
    start = (u8)(blind_noise[(u8)((t >> 6) + slot) & 31] & 31);
    return (u8)((u8)((t & 63) - start) >= (u8)(4 + ((hs >> 1) & 3)));
}

// oam_slot is written once at spawn (4 + slot, below 0x80) and read by
// nothing, so its top bit marks "taken off screen by Blind for this pass".
#define BLIND_HID 0x80

void blind_hide_begin(void) BANKED {
    u8 slot;
    entity_t *e = entities;
    for (slot = 0; slot < MAX_ENTITIES; ++slot, ++e) {
        if (e->type != ENT_ENEMY
            || (e->flags & (EF_ACTIVE | EF_ON_SCREEN)) != (EF_ACTIVE | EF_ON_SCREEN))
            continue;
        if (!blind_slot_hidden(slot)) continue;
        e->flags &= (u8)~EF_ON_SCREEN;
        e->oam_slot |= BLIND_HID;
    }
}

void blind_hide_end(void) BANKED {
    u8 slot;
    entity_t *e = entities;
    for (slot = 0; slot < MAX_ENTITIES; ++slot, ++e) {
        if (!(e->oam_slot & BLIND_HID)) continue;
        e->oam_slot &= (u8)~BLIND_HID;
        e->flags |= EF_ON_SCREEN;
    }
}


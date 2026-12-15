#pragma bank 33
// Banks 1-31 are full; new files live in bank 32 and up.
// Moved out of status.c (bank 13) to make room for the #316 crawler rules.

#include <gb/gb.h>

#include "core/types.h"
#include "content.h"
#include "game/status.h"
#include "game/dungeon_law.h"
#include "game/pickup.h"

u8 status_hostile_kind_for_enemy(u8 eid) BANKED {
    switch (eid) {
        case ENEMY_SHADE:          return QSTATUS_BLIND;
        case ENEMY_WARLOCK:
        case ENEMY_DREAD_BELL:     return QSTATUS_MUTE;
        case ENEMY_ROPE:
        case ENEMY_FACET_RAM:      return QSTATUS_BLEED;
        case ENEMY_FOLD_STAR:      return QSTATUS_STOP;
        case ENEMY_GLOAM_LEECH:    return QSTATUS_CURSE;
        case ENEMY_CINDER_MAW:
        case ENEMY_CINDER_KITE:    return QSTATUS_BURN;
        case ENEMY_MIRROR_MOTH:    return QSTATUS_INVERSION;
        case ENEMY_MIRE_SPORE:
        case ENEMY_BRAMBLE_SPRITE: return QSTATUS_POISON;
        case ENEMY_RUNE_LANTERN:
        case ENEMY_DUSK_MIDGE:     return QSTATUS_CONFUSION;
        case ENEMY_BOG_TOAD:       return QSTATUS_BRITTLE;
        case ENEMY_FROST_LANCER:   return QSTATUS_SLOW;
        case ENEMY_BUBBLE:         return QSTATUS_DISARM;
        // #1293: the Veil Magus's telegraphed bolt seals both buttons;
        // the Hollow Censer's smoke and the Bane Brute's shove tire.
        case ENEMY_VEIL_MAGUS:     return QSTATUS_SEAL;
        case ENEMY_HOLLOW_CENSER:
        case ENEMY_BANE_BRUTE:     return STATUS_PROC_TIRED;
        default:                   return QSTATUS_NONE;
    }
}

// #226: DISARM locks the weapon, not the hands. A press that has a
// contextual target in reach (a resident to talk to, the law altar or
// switch underfoot) keeps its A so the room can act on it. Shop shelves
// already read raw input, and chests open on touch.
u8 status_disarm_keeps_a(void) BANKED {
    u8 kind, topic;
    return dungeon_law_player_at_switch()
        || pickup_nearby_speaker(&kind, &topic);
}

// Moved from status.c (bank 13) for #226's room. Its state stays in status.c.
extern u8 confusion_mode;
extern u8 confusion_streak;

static u8 remap_dirs(u8 value, u8 mode) {
    u8 out = (u8)(value & (u8)~(J_LEFT | J_RIGHT | J_UP | J_DOWN));
    if (mode == 0) { // quarter-turn clockwise
        if (value & J_UP) out |= J_RIGHT;
        if (value & J_RIGHT) out |= J_DOWN;
        if (value & J_DOWN) out |= J_LEFT;
        if (value & J_LEFT) out |= J_UP;
    } else if (mode == 1) { // horizontal mirror
        if (value & J_UP) out |= J_UP;
        if (value & J_DOWN) out |= J_DOWN;
        if (value & J_LEFT) out |= J_RIGHT;
        if (value & J_RIGHT) out |= J_LEFT;
    } else if (mode == 2) { // half-turn
        if (value & J_UP) out |= J_DOWN;
        if (value & J_DOWN) out |= J_UP;
        if (value & J_LEFT) out |= J_RIGHT;
        if (value & J_RIGHT) out |= J_LEFT;
    } else { // diagonal mirror: axes exchange
        if (value & J_UP) out |= J_LEFT;
        if (value & J_LEFT) out |= J_UP;
        if (value & J_DOWN) out |= J_RIGHT;
        if (value & J_RIGHT) out |= J_DOWN;
    }
    return out;
}

void status_player_filter_input(u8 *keys, u8 *pressed) BANKED {
    u8 dirs = (u8)(*keys & (J_LEFT | J_RIGHT | J_UP | J_DOWN));
    if (player_status_kind == QSTATUS_STOP) {
        *keys &= (u8)~(J_LEFT | J_RIGHT | J_UP | J_DOWN | J_A | J_B);
        *pressed &= (u8)~(J_LEFT | J_RIGHT | J_UP | J_DOWN | J_A | J_B);
        return;
    }
    if (player_status_kind == QSTATUS_DISARM
        || player_status_kind == QSTATUS_SEAL) {
        // #226: talking and altars still answer A (never with B: Oath).
        if ((*pressed & J_A) && !(*keys & J_B) && status_disarm_keeps_a())
            return;
        *keys &= (u8)~J_A;
        *pressed &= (u8)~J_A;
        // #1293: Seal takes B too, so A+B (Oath) is gone with it.
        if (player_status_kind == QSTATUS_SEAL) {
            *keys &= (u8)~J_B;
            *pressed &= (u8)~J_B;
        }
        return;
    }
    if (player_status_kind == QSTATUS_SLOW && (status_clock & 1)) {
        *keys &= (u8)~(J_LEFT | J_RIGHT | J_UP | J_DOWN);
        *pressed &= (u8)~(J_LEFT | J_RIGHT | J_UP | J_DOWN);
        return;
    }
    if (player_status_kind != QSTATUS_CONFUSION) return;
    // No reshuffle. Standing still for 1 s shortens the effect by 8 beats.
    if (!dirs) {
        if (++confusion_streak >= 60) {
            confusion_streak = 0;
            if (player_status_ticks > 8) player_status_ticks = (u8)(player_status_ticks - 8);
            else player_status_ticks = 1;
        }
    } else confusion_streak = 0;
    *keys = remap_dirs(*keys, confusion_mode);
    *pressed = remap_dirs(*pressed, confusion_mode);
}

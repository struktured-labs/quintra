#pragma bank 33
// Banks 1-31 are full; new files live in bank 32 and up.
// Moved out of status.c (bank 13) to make room for the #316 crawler rules.

#include <gb/gb.h>

#include "core/types.h"
#include "content.h"
#include "game/status.h"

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
        default:                   return QSTATUS_NONE;
    }
}

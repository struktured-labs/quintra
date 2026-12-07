#ifndef GAME_CLAW_KNOCK_H
#define GAME_CLAW_KNOCK_H
#include "core/types.h"
#include "game/entity.h"

// Packed knockback direction: bits 0-1 = x + 1, bits 2-3 = y + 1, each axis
// -1/0/+1. CLAW_KNOCK_NONE (0, 0) means no push.
#define CLAW_KNOCK_NONE 0x05
u8 claw_knock_dir(const entity_t *shot, const entity_t *ej) BANKED;
// Nonzero for a MAX Whirlwind blade, whose hits skip hit-stop (#544).
u8 claw_is_whirlwind(const entity_t *shot) BANKED;

#endif

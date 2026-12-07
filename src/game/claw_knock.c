#pragma bank 33
// Banks 1-31 are full; new files live in bank 32 and up.
//
// #447: Claw Sword segments are parented to the hero and never travel
// (vx = vy = 0; only Sword Dive sets a leg direction), so a blade hit used to
// carry no knockback at all. A blade hit now knocks the body straight away
// from the hero's centre, which is the stab's aim and the spin's outward
// edge. The MAX Whirlwind keeps bodies in its ring for its once-per-
// revolution re-hit, so its blades still do not push. Kept out of
// combat_shot_hit.c because bank 16 is at its emergency floor.
#include <gb/gb.h>
#include "core/types.h"
#include "game/claw_knock.h"
#include "game/entity.h"
#include "game/player.h"
#include "game/projectile.h"
#include "game/wolfkin_sword.h"

static u8 claw_axis(i16 d) {
    return (d > 2) ? 2 : (d < -2) ? 0 : 1;
}

u8 claw_knock_dir(const entity_t *shot, const entity_t *ej) BANKED {
    if (shot->ai_data[6] != PROJ_AUX_WOLFKIN_FANG
        || (shot->ai_data[7] & SWORD_MAX_BLADE))
        return CLAW_KNOCK_NONE;
    return (u8)(claw_axis((i16)(FIX8_TO_INT(ej->x) + (ej->hitbox >> 5)
                                - (player.x + 8)))
                | (claw_axis((i16)(FIX8_TO_INT(ej->y)
                                   + ((ej->hitbox & 0x0F) >> 1)
                                   - (player.y + 8))) << 2));
}

// #544: a MAX Whirlwind blade (wolfkin_max.c). Its cuts and kills never
// freeze the world: the whirlwind is one continuous turn.
u8 claw_is_whirlwind(const entity_t *shot) BANKED {
    return (u8)(shot->ai_data[6] == PROJ_AUX_WOLFKIN_FANG
        && (shot->ai_data[7] & (SWORD_MAX_BLADE | 0x80))
            == (SWORD_MAX_BLADE | 0x80));
}

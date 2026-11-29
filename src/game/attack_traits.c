#pragma bank 15

#include <gb/gb.h>

#include "core/types.h"
#include "game/entity.h"
#include "game/projectile.h"

/* Shared by every A-weapon spawn path, including the parented Longblade.
 * Masking palette with 0xF8 keeps SPR_SWORD_PROP's VRAM-bank bit so steel
 * art does not fall into bank 0; traveling shots start at palette 2, so
 * the same mask still yields 4 (power/blood) or 5 (swift gold). */
void projectile_apply_attack_traits(entity_t *e) BANKED {
    if ((g_player_attack_traits & ATTACK_TRAIT_POWER)
        && e->hitbox <= 0xAA) e->hitbox = (u8)(e->hitbox + 0x11);
    if (g_player_attack_traits & ATTACK_TRAIT_SWIFT) {
        if (e->vx > 0) e->vx++;
        else if (e->vx < 0) e->vx--;
        if (e->vy > 0) e->vy++;
        else if (e->vy < 0) e->vy--;
        e->palette = (u8)((e->palette & 0xF8) | 5);
    }
    if (g_player_attack_traits & (ATTACK_TRAIT_POWER | ATTACK_TRAIT_BLOOD))
        e->palette = (u8)((e->palette & 0xF8) | 4);
}

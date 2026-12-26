#pragma bank 59   /* pinned: see bullet_kit.h for the kit's banks */
// Was a monster's shot aimed at the hero (#1766, bullet_stage.c)?
#include <gb/gb.h>

#include "game/bullet_kit.h"
#include "game/player.h"

// Will this shot pass within 14 px of the hero? Fly it on in steps. (Most
// monsters fire in eight directions; a ring of eight leaves 17 px at 44.)
// It stops at the edge: past it, u8 would bring the shot in from behind.
u8 kit_aimed(const entity_t *e) BANKED {
    u8 x = (u8)(e->x + 3), y = (u8)(e->y + 3), n = 45;
    u8 hx = (u8)(player.x + 22), hy = (u8)(player.y + 26);
    do {
        u8 ox = x, oy = y;
        x = (u8)(x + e->vx);
        y = (u8)(y + e->vy);
        if ((e->vx < 0) ? x > ox : x < ox) return 0;
        if ((e->vy < 0) ? y > oy : y < oy) return 0;
        if ((u8)(hx - x) < 28u && (u8)(hy - y) < 28u) return 1;
    } while (--n);
    return 0;
}

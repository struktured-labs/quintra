#pragma bank 38
// #210 slice 4: the Claw Sword form's hit pop (spec 2026-12-10, section 10).
// Its tile is window tile 14 (wolfkin_sword_art.c claw_pop_load).
#include <gb/gb.h>
#include "core/types.h"
#include "game/entity.h"
#include "game/player.h"
#include "game/projectile.h"
#include "game/wolfkin_sword.h"
#include "game/claw_forms.h"

BANKREF(claw_pop_spawn)

// The pop starts on the struck body's hitbox centre and drifts 2 px a frame
// across the line of the strike (up from a side hit, right from a vertical
// one), so neither the body nor the blade lane covers it: OBJ priority
// would draw both over it. 8 frames, 16 px.
void claw_pop_spawn(u8 enemy_idx) BANKED {
    const entity_t *ej = &entities[enemy_idx];
    i16 cx = (i16)(FIX8_TO_INT(ej->x) + (ej->hitbox >> 5));
    i16 cy = (i16)(FIX8_TO_INT(ej->y) + ((ej->hitbox & 0x0F) >> 1));
    i16 dx = (i16)(cx - (player.x + 8));
    i16 dy = (i16)(cy - (player.y + 8));
    u8 f = fx_spawn((u8)SPR_CLAW_POP, SPR_SWORD_PROP, (i16)(cx - 4),
        (i16)(cy - 4), 8);
    if (f == 0xFF) return;
    if (dx < 0) dx = (i16)-dx;
    if (dy < 0) dy = (i16)-dy;
    entities[f].ai_data[6] = PROJ_AUX_BEAM_TRAIL;
    if (dx >= dy) entities[f].vy = -2;
    else entities[f].vx = 2;
}

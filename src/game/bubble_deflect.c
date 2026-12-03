#pragma bank 33

#include <gb/gb.h>

#include "audio/sfx.h"
#include "core/types.h"
#include "game/enemy_ai.h"
#include "game/enemy_bubble.h"
#include "game/entity.h"
#include "render/tiles.h"

/* Lives outside bank 26 (enemy_bubble.c), which is near its floor. */
u8 bubble_reject_hit(u8 shot_idx, u8 enemy_idx) BANKED {
    entity_t *shot;
    entity_t *e;
    if (shot_idx >= MAX_ENTITIES || enemy_idx >= MAX_ENTITIES) return 0;
    e = &entities[enemy_idx];
    if (e->ai_data[2] != ENEMY_AUX_BUBBLE_IMMORTAL) return 0;
    shot = &entities[shot_idx];
    /* Deflect: reverse a shot that is still closing on the body and step it
       out so it cannot immediately re-collide. A slow shot that is already
       leaving (or a stationary melee arc / art carrier) is left alone, or it
       would flip back and forth inside the hitbox. Damage stays 0 either way
       (the caller stops the walk; the shot itself is not despawned). */
    {
        i16 dx = (i16)(FIX8_TO_INT(e->x) - FIX8_TO_INT(shot->x));
        i16 dy = (i16)(FIX8_TO_INT(e->y) - FIX8_TO_INT(shot->y));
        /* Sign-only "closing" test: +1 per axis moving toward the body,
           -1 per axis moving away (no multiply, no overflow). */
        i8 closing = 0;
        if (shot->vx) closing += ((shot->vx > 0) == (dx > 0)) ? 1 : -1;
        if (shot->vy) closing += ((shot->vy > 0) == (dy > 0)) ? 1 : -1;
        if (closing > 0) {
            shot->vx = (i8)(-shot->vx);
            shot->vy = (i8)(-shot->vy);
            if (shot->vx) shot->x = (ppos_t)(shot->x + shot->vx);
            if (shot->vy) shot->y = (ppos_t)(shot->y + shot->vy);
            if (shot->vx) shot->x = (ppos_t)(shot->x + shot->vx);
            if (shot->vy) shot->y = (ppos_t)(shot->y + shot->vy);
        }
    }
    /* One flash + tick per beat, not one per overlapping frame: a held melee
       art otherwise sprayed impact FX and SFX_TICK on most frames. */
    if (!e->ai_data[BUBBLE_DEFLECT_CD]) {
        e->ai_data[BUBBLE_DEFLECT_CD] = BUBBLE_DEFLECT_BEAT;
        e->ai_data[7] = 6;
        fx_spawn(SPR_FX_IMPACT, 0,
            FIX8_TO_INT(shot->x), FIX8_TO_INT(shot->y), 6);
        sfx_play(SFX_TICK);
    }
    return 1;
}

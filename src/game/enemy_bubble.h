#ifndef QUINTRA_GAME_ENEMY_BUBBLE_H
#define QUINTRA_GAME_ENEMY_BUBBLE_H

#include "core/types.h"
#include "game/entity.h"

/* ai_data[3]: frames until the next deflect flash/tick may play. */
#define BUBBLE_DEFLECT_CD   3
#define BUBBLE_DEFLECT_BEAT 12

void bubble_tick(entity_t *e) BANKED;
void tiles_load_bubble_sprite(void) BANKED;
u8 bubble_reject_hit(u8 shot_idx, u8 enemy_idx) BANKED;

#endif

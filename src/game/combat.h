#ifndef QUINTRA_GAME_COMBAT_H
#define QUINTRA_GAME_COMBAT_H


#include <gb/gb.h>
#include "core/types.h"

// Frames to freeze the room loop for impact weight (set by combat, ticked
// down + honored by room_tick).
extern u8 g_hitstop;

// Called per-frame after entity updates. Resolves:
//   - player-projectile vs enemy
//   - enemy vs player (respects iframes)
//   - decrements player iframes / fire cooldown
// Returns 1 if player just died this frame (HP went to 0).
u8 combat_resolve(void) BANKED;

// Clears the lingering player-shot hurtbox so a later frame cannot reuse it.
void combat_reset_shot_box(void) BANKED;

// Broad phase for cutting shots (#763, combat_filter.c): fills `list` with
// up to CUT_LIST_MAX slots, ascending, that any cutting shot can act on;
// CUT_LIST_OFF when there are under two such shots or too many slots.
#define CUT_LIST_MAX 8
#define CUT_LIST_OFF 0xFF
u8 combat_cut_broad(u8 *list) BANKED;

#endif

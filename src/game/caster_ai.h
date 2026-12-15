#ifndef QUINTRA_GAME_CASTER_AI_H
#define QUINTRA_GAME_CASTER_AI_H

#include <gb/gb.h>
#include "core/types.h"
#include "game/entity.h"
#include "content.h"

// #1279: the Veil Magus and Hex Walker ticks (caster_ai.c).
void caster_veil_tick(entity_t *e, const enemy_def_t *def) BANKED;
void caster_hex_tick(entity_t *e, const enemy_def_t *def) BANKED;
// The Hex Walker wave's trail segment, from projectile_update_hostile.
void caster_wave_trail(entity_t *e) BANKED;
// The ring's pop: a soft CH4 noise that decays to silence.
void sfx_play_ring_pop(void) BANKED;

#endif

#ifndef QUINTRA_FOLD_BLOOM_H
#define QUINTRA_FOLD_BLOOM_H

#include "core/types.h"
#include "game/entity.h"

// Fold Star fractal bloom (#263 slice 2), for depth N >= 2.
// begin: snaps the core to its cell, uploads the tendril tiles and returns
//        the expanded-phase length in frames (0 = no bloom, use the echoes).
// tick:  one expanded frame: grows / retracts cells and hurts on hot cells.
// end:   restores every cell to the room's tile.
u8   fold_bloom_begin(entity_t *e) BANKED;
void fold_bloom_tick(entity_t *e) BANKED;
void fold_bloom_end(entity_t *e) BANKED;

#endif

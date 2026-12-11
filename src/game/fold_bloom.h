#ifndef QUINTRA_FOLD_BLOOM_H
#define QUINTRA_FOLD_BLOOM_H

#include "core/types.h"
#include "game/entity.h"

// Fold Star fractal bloom (#263 slice 2), for depth N >= 2.
// begin: snaps the core to its cell, uploads the tendril tiles and returns
//        the expanded-phase length in frames (0 = no bloom, use the echoes).
// tick:  one expanded frame: grows / retracts cells and hurts on hot cells.
// end:   restores every cell to the room's tile.
// Busy-room valve (#707): when this many enemies other than Fold Stars are
// awake on camera, a beat uses the plain echo instead of a bloom; N itself is
// kept, so the star blooms again once the room thins. Six on-camera crawlers
// already fill ~99% of a frame, and a bloom on top cost ~10% of the loop
// rate. 0 disables the valve.
#define FOLD_BLOOM_BUSY 6
u8   fold_bloom_begin(entity_t *e) BANKED;
void fold_bloom_tick(entity_t *e) BANKED;
void fold_bloom_end(entity_t *e) BANKED;

#endif

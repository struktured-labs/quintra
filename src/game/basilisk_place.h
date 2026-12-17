#ifndef QUINTRA_BASILISK_PLACE_H
#define QUINTRA_BASILISK_PLACE_H

#include <gb/gb.h>

#include "core/types.h"
#include "game/entity.h"

/* Basilisk family placement (#1176): the 32x32 body never rests on a wall. */
u8 basilisk_body_clear(i16 x, i16 y) BANKED;
void basilisk_settle(entity_t *e, i16 x, i16 y) BANKED;

#endif

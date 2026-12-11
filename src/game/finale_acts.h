#ifndef QUINTRA_FINALE_ACTS_H
#define QUINTRA_FINALE_ACTS_H
#include <gb/gb.h>
#include "game/entity.h"
// Blood Hydra / Void Lord Act II-IV volleys. Returns 1 when it fired and
// set the volley cadence; 0 hands the beat to the base volley.
u8 finale_volley(entity_t *e) BANKED;
#endif

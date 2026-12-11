#ifndef QUINTRA_FOLD_DEPTH_H
#define QUINTRA_FOLD_DEPTH_H

#include "core/types.h"
#include "game/entity.h"

// Fold Star tendril depth (#263). Stored in ai_data[5], which no other
// Fold Star path touches:
//   bit 7    depth assigned
//   bit 6    a fractal bloom is out (slice 2, fold_bloom.c)
//   bits 1-2 N, 1..3 (1 = today's echo bloom, 2..3 = fractal form)
//   bit 0    laser alternation, reserved for a later slice (0 = diagonal)
#define FOLD_DEPTH_SET    0x80
#define FOLD_BLOOMING     0x40
#define FOLD_MAX_FRACTAL  2
#define FOLD_DEPTH(e)     ((u8)(((e)->ai_data[5] >> 1) & 3))

void fold_star_assign_depth(entity_t *e) BANKED;

#endif

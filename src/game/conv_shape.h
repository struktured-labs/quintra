#ifndef QUINTRA_GAME_CONV_SHAPE_H
#define QUINTRA_GAME_CONV_SHAPE_H

#include "core/types.h"

// Spawn Spirit Convergence lane k (0-7) in the hero's shape (#214 gap 6;
// conv_shape.c). Returns the projectile slot, or 0xFF.
u8 conv_shape_spawn(u8 k, u8 dmg) BANKED;

#endif

#ifndef QUINTRA_ROOM_SWEEP_H
#define QUINTRA_ROOM_SWEEP_H

#include "core/types.h"

// room_tick's every-frame hostile sweep (#1075), in SM83 in bank 38: the
// alive count for room clear and the Director, and the (mini)boss for the
// HP overlay. Returns the alive count; sets room_sweep_boss_i (0xFF: none)
// and room_sweep_boss_max (0 unless a Stone Sentinel or hunt target).
extern u8 room_sweep_boss_i, room_sweep_boss_max;
u8 room_enemy_sweep(void) BANKED;

#endif

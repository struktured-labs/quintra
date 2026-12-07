#pragma bank 33
// Banks 1-31 are full; new files live in bank 32 and up.
#include <gb/gb.h>
#include "core/rng.h"

// #213: see rng.h. Scaling one byte keeps every percentile chance within
// 0.4 points of its label, where rng_range(100) inflated low chances.
u8 rng_percent(void) BANKED {
    return (u8)(((u16)rng_next_u8() * 100u) >> 8);
}

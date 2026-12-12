// xorshift32 — must match tools/crates/quintra-procgen/src/rng.rs bit-for-bit.
#ifndef QUINTRA_CORE_RNG_H
#define QUINTRA_CORE_RNG_H

#include <gb/gb.h>
#include "core/types.h"

extern u32 rng_state;

void  rng_seed(u32 seed);
u32   rng_next(void);
u8    rng_next_u8(void);
u8    rng_range(u8 n);          // [0, n): u8 % n, so biased low unless n | 256
u16   rng_range16(u16 n);
u8    rng_mod8(u8 v, u8 n);   // v % n for n > 0, without __moduchar

// A percentile roll in [0, 100) for "rng_percent() < chance" (#213). It
// scales one byte instead of taking it mod 100: rng_range(100) gave 0-55
// three times in 256 and 56-99 twice, so a 42% chance landed 49.2%, a 50%
// shrug 58.6%, and a 70/25/5 table 76.6/19.5/3.9. Scaled, every chance is
// within 0.4 points of its label. Draws exactly one byte, like rng_range.
u8    rng_percent(void) BANKED;   // src/core/rng_percent.c, bank 33

#endif

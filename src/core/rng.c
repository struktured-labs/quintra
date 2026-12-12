#include "core/rng.h"

// main() seeds before any screen can consume randomness. Keeping this in BSS
// avoids shipping a duplicate four-byte initializer in scarce bank zero.
u32 rng_state;

void rng_seed(u32 seed) {
    rng_state = (seed == 0UL) ? 0xDEADBEEFUL : seed;
}

// xorshift32 (13, 17, 5), pinned by the Rust reference and the procgen
// parity check. In SM83 asm (#755): the C version spent ~1000 cycles a call
// on 32-bit shifts, ~2.7 frames of a Riftwild seam. Same state, same result.
// x is held as D:E:B:C (byte 3..0, SDCC's u32 return order). A left shift by
// 5 sends byte k to (rl5(b[k]) & 0xE0) | (rl5(b[k-1]) & 0x1F), where rl5 is
// a rotate left by 5 (swap + rlca); bytes are updated high to low so every
// term reads an unmodified byte. x << 13 is that shifted up one more byte.
u32 rng_next(void) __naked {
__asm
    ld hl,#_rng_state
    ld a,(hl+)
    ld c,a
    ld a,(hl+)
    ld b,a
    ld a,(hl+)
    ld e,a
    ld d,(hl)
    ; x ^= x << 13: b3 ^= y2, b2 ^= y1, b1 ^= y0 (y = x << 5)
    ld a,e
    swap a
    rlca
    ld l,a
    ld a,b
    swap a
    rlca
    ld h,a
    ld a,l
    and a,#0xE0
    ld l,a
    ld a,h
    and a,#0x1F
    or a,l
    xor a,d
    ld d,a
    ld a,c
    swap a
    rlca
    ld l,a
    ld a,h
    and a,#0xE0
    ld h,a
    ld a,l
    and a,#0x1F
    or a,h
    xor a,e
    ld e,a
    ld a,l
    and a,#0xE0
    xor a,b
    ld b,a
    ; x ^= x >> 17: b0 ^= (b3 << 7) | (b2 >> 1), b1 ^= b3 >> 1
    ld a,d
    srl a
    ld h,a
    ld a,e
    rra
    xor a,c
    ld c,a
    ld a,h
    xor a,b
    ld b,a
    ; x ^= x << 5: b3 ^= y3, b2 ^= y2, b1 ^= y1, b0 ^= y0
    ld a,e
    swap a
    rlca
    ld l,a
    ld a,d
    swap a
    rlca
    and a,#0xE0
    ld h,a
    ld a,l
    and a,#0x1F
    or a,h
    xor a,d
    ld d,a
    ld a,b
    swap a
    rlca
    ld h,a
    ld a,l
    and a,#0xE0
    ld l,a
    ld a,h
    and a,#0x1F
    or a,l
    xor a,e
    ld e,a
    ld a,c
    swap a
    rlca
    ld l,a
    ld a,h
    and a,#0xE0
    ld h,a
    ld a,l
    and a,#0x1F
    or a,h
    xor a,b
    ld b,a
    ld a,l
    and a,#0xE0
    xor a,c
    ld c,a
    ld hl,#_rng_state
    ld a,c
    ld (hl+),a
    ld a,b
    ld (hl+),a
    ld a,e
    ld (hl+),a
    ld (hl),d
    ret
__endasm;
}

u8 rng_next_u8(void) {
    return (u8)(rng_next() & 0xFFUL);
}

// v % n (n > 0) as an 8-step shift-subtract remainder (#755). SDCC's
// __moduchar cost ~2600 cycles a call; Riftwild set-piece placement takes
// two remainders per probe. Same value for every v and n.
u8 rng_mod8(u8 v, u8 n) __naked {
    v; n;
__asm
    ld d,e          ; divisor n
    ld e,a          ; dividend v
    xor a,a         ; remainder
    ld b,#8
40000$:
    sla e
    rla
    jr c,40010$     ; remainder overflowed a byte: it is >= n
    cp a,d
    jr c,40020$
40010$:
    sub a,d
40020$:
    dec b
    jr nz,40000$
    ret
__endasm;
}

// rng_next_u8() % n via rng_mod8(); n == 0 returns 0 without drawing.
u8 rng_range(u8 n) __naked {
    n;
__asm
    or a,a
    ret z
    push af
    call _rng_next
    pop af
    ld e,a
    ld a,c
    jp _rng_mod8
__endasm;
}

u16 rng_range16(u16 n) {
    if (n == 0) return 0;
    return (u16)(rng_next() & 0xFFFFUL) % n;
}

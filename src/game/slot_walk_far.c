#pragma bank 67   /* pinned: autobank packs into the first bank with room and ignores its floor */
// The next active entity of a type from a slot, for 32-slot scans whose
// matches are few (#1226). Banked: a call costs ~150 clocks a match, the C
// walk it replaces ~350 clocks a slot.

#include <gb/gb.h>
#include <stddef.h>

#include "core/types.h"
#include "game/entity.h"

// #1226: from slot i, the next active entity of the given type; 0xFF past
// the table. Not a home function: one would move the home bank's later
// code, GBDK's interrupt handlers with it. A C walk of all 32 slots cost ~350 clocks a slot, and a
// village pass paid it several times for scans that match two or three
// slots. Reads live state on each call, so a kill or spawn in the caller's
// loop body is seen as before.
// sdcccall(1): i in A, type in E.
typedef char entity_next_of_type_layout[(EF_ACTIVE == 0x01
    && MAX_ENTITIES == 32 && sizeof(entity_t) == 28
    && offsetof(entity_t, type) == 0 && offsetof(entity_t, flags) == 1)
    ? 1 : -1];
static u8 entity_next_of_type(u8 i, u8 type) __naked {
    (void)i; (void)type;
    __asm
        ld  b, e            ; b = type
        ld  c, a            ; c = slot
        ld  l, a
        ld  h, #0
        add hl, hl
        add hl, hl
        ld  d, h
        ld  e, l            ; de = 4i
        add hl, hl
        add hl, hl
        add hl, hl          ; hl = 32i
        ld  a, l
        sub a, e
        ld  l, a
        ld  a, h
        sbc a, d
        ld  h, a            ; hl = 28i
        ld  de, #_entities
        add hl, de
    1$:
        ld  a, c
        cp  a, #32          ; MAX_ENTITIES
        jr  nc, 9$
        ld  a, (hl+)        ; type; hl = e + 1
        cp  a, b
        jr  nz, 7$
        bit 0, (hl)         ; EF_ACTIVE
        jr  z, 7$
        ld  a, c
        ret
    7$:
        ld  de, #27         ; e + 1 -> the next slot
        add hl, de
        inc c
        jr  1$
    9$:
        ld  a, #0xFF
        ret
    __endasm;
}

u8 entity_next_of_type_far(u8 i, u8 type) BANKED {
    return entity_next_of_type(i, type);
}

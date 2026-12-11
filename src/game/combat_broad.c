#pragma bank 37

/* Broad phase for cutting shots (#763), run once per combat_player_shots.
 * Will-max Wolfkin puts three to five blade segments on screen and each
 * walked all 32 slots every frame, though on average under one body is in
 * reach of any of them. One walk over the union of their boxes lists the
 * slots any of them can act on; combat.c then starts each shot's exact
 * walk only at listed slots. It is its own file, pinned to bank 37,
 * because the walk's bank 23 and combat's bank 3 have no room. */

#include <gb/gb.h>
#include <stddef.h>
#include "core/types.h"
#include "game/entity.h"
#include "game/combat.h"
#include "game/projectile.h"

extern i16 shot_sx, shot_sy, shot_right, shot_bottom;
u8 combat_next_cut_candidate(u8 i, u8 start) BANKED;
// Next slot >= k holding a shot combat_player_shots sends down
// combat_scan_listed: active, player-owned projectile, ai_data[2] set,
// ai_data[6] neither splash nor vortex. 0xFF when none remain.
// sdcccall(1): k in A, result in A. The same scan in C cost ~5% of a frame.
typedef char cut_shot_layout[(ENT_PROJECTILE == 1 && EF_ACTIVE == 0x01
    && EF_PLAYER_PROJ == 0x10 && PROJ_AUX_SPLASH == 0xF2
    && PROJ_AUX_VORTEX == 0xF0 && MAX_ENTITIES == 32 && sizeof(entity_t) == 28
    && offsetof(entity_t, type) == 0 && offsetof(entity_t, flags) == 1
    && offsetof(entity_t, ai_data) == 17) ? 1 : -1];
static u8 cut_next_shot(u8 k) __naked {
    k;
    __asm
        ld  c, a            ; c = k
        cp  a, #32
        jr  nc, 9$
        ld  l, a            ; hl = entities + 1 + k * 28 (32k - 4k)
        ld  h, #0
        add hl, hl
        add hl, hl
        ld  d, h
        ld  e, l
        add hl, hl
        add hl, hl
        add hl, hl
        ld  a, l
        sub a, e
        ld  l, a
        ld  a, h
        sbc a, d
        ld  h, a
        ld  de, #(_entities + 1)
        add hl, de          ; hl -> flags
    1$:
        ld  a, (hl)
        and a, #0x11        ; EF_ACTIVE | EF_PLAYER_PROJ
        cp  a, #0x11
        jr  nz, 3$
        dec hl
        ld  a, (hl)         ; type
        inc hl
        dec a               ; ENT_PROJECTILE
        jr  nz, 3$
        ld  d, h
        ld  e, l
        ld  a, #18          ; flags + 18 = ai_data[2]
        add a, e
        ld  e, a
        adc a, d
        sub a, e
        ld  d, a
        ld  a, (de)
        or  a, a
        jr  z, 3$
        inc de
        inc de
        inc de
        inc de              ; ai_data[6]
        ld  a, (de)
        cp  a, #0xF2        ; PROJ_AUX_SPLASH
        jr  z, 3$
        cp  a, #0xF0        ; PROJ_AUX_VORTEX
        jr  z, 3$
        ld  a, c
        ret
    3$:
        inc c
        bit 5, c
        jr  nz, 9$
        ld  de, #28
        add hl, de
        jr  1$
    9$:
        ld  a, #0xFF
        ret
    __endasm;
}

static void cut_lo(i16 *d, i16 v) { if (v < *d) *d = v; }
static void cut_hi(i16 *d, i16 v) { if (v > *d) *d = v; }

u8 combat_cut_broad(u8 *list) BANKED {
    u8 i = 0, n = 0, shots = 0;
    i16 keep_sx = shot_sx, keep_sy = shot_sy;
    i16 keep_right = shot_right, keep_bottom = shot_bottom;
    // The walk reads only these four, so they accumulate the union here
    // and are put back afterwards: a pass whose shots are all stopped
    // leaves the box exactly as it found it.
    shot_sx = shot_sy = 0x7FFF;
    shot_right = shot_bottom = (i16)-0x8000;
    for (; (i = cut_next_shot(i)) != 0xFF; ++i) {
        // The box combat_load_shot_box builds for it.
        const entity_t *s = &entities[i];
        i16 v = s->x;
        cut_lo(&shot_sx, v);
        cut_hi(&shot_right, (i16)(v + (u8)(s->hitbox >> 4)));
        v = s->y;
        cut_lo(&shot_sy, v);
        cut_hi(&shot_bottom, (i16)(v + (u8)(s->hitbox & 0x0F)));
        shots++;
    }
    // Each shot's box lies inside the union and the test is a strict
    // signed overlap, so the union's slots are a superset of each shot's.
    // One cutting shot gains nothing from a list.
    if (shots < 2) n = CUT_LIST_OFF;
    else for (i = 0; (i = combat_next_cut_candidate(0xFF, i)) != 0xFF; ++i) {
        if (n == CUT_LIST_MAX) { n = CUT_LIST_OFF; break; }
        list[n++] = i;
    }
    shot_sx = keep_sx; shot_sy = keep_sy;
    shot_right = keep_right; shot_bottom = keep_bottom;
    return n;
}

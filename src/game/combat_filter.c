#pragma bank 23

#include <gb/gb.h>
#include <stddef.h>

#include "core/types.h"
#include "game/entity.h"
#include "game/hexa_boss.h"
#include "render/large_boss.h"

// Shot box of the current player shot (combat.c, combat_load_shot_box).
extern i16 shot_sx, shot_sy, shot_right, shot_bottom;
extern u8 shot_sx_b, shot_sy_b, shot_right_b, shot_bottom_b, shot_box_wide;

// A resolved stroke leaves this hurtbox in WRAM. Discard it at the end of
// combat_resolve so a later overlap cannot chip a body with an unplaced
// shot (impact at 0,0, damage 0 becoming 1). right/bottom at I16_MIN makes
// (right <= x) true for every i16 body, including those that straddle 0.
// Lives in this bank so the call from combat_resolve is a real side effect.
void combat_reset_shot_box(void) BANKED {
    shot_sx = shot_sy = 0;
    shot_right = shot_bottom = (i16)-0x8000;
    shot_sx_b = shot_sy_b = 0;
    shot_right_b = shot_bottom_b = 0;
    shot_box_wide = 0;
}

// Next slot >= j, other than `skip`, that the cutting shot `skip` acts on:
// an active on-screen enemy or active hostile (non-player) shot whose box
// overlaps the shot box (exact SHOT_MISSES, signed 16-bit), or the giant /
// Hexa body, whose own overlap test stays in combat.c. 0xFF when none
// remain. Will-max Wolfkin walks this for every blade every frame. The
// overlap test used to be C, and SDCC rebuilt &entities[j] and reloaded x
// for each body: ~600 clocks a candidate (#763). Here the slot stays in HL.
// sdcccall(1): j in A, skip in E.
// Signed a < b: flip both sign bits, then the borrow of a - b. The flip is
// set up before the low-byte sub because xor clears carry.
// Layout: type +0, flags +1, x +3, y +7, hitbox +25, 28-byte entities.
typedef char cut_next_live_layout[(ENT_PROJECTILE == 1 && ENT_ENEMY == 2
    && EF_ACTIVE == 0x01 && EF_ON_SCREEN == 0x04 && EF_PLAYER_PROJ == 0x10
    && MAX_ENTITIES == 32 && sizeof(entity_t) == 28
    && offsetof(entity_t, type) == 0 && offsetof(entity_t, flags) == 1
    && offsetof(entity_t, x) == 3 && offsetof(entity_t, y) == 7
    && offsetof(entity_t, hitbox) == 25 && sizeof(ppos_t) == 2)
    ? 1 : -1];
static u8 cut_next_hit(u8 j, u8 skip) __naked {
    j; skip;
    __asm
        ld  b, e            ; b = skip
        ld  c, a            ; c = j
        cp  a, #32
        jr  nc, 9$
        ld  l, a            ; hl = entities + j * 28 (32j - 4j)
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
        ld  de, #_entities
        add hl, de
        inc hl              ; the walk keeps hl on the slot's flags byte
        ld  de, #28         ; and de = stride: an empty slot costs 14 M
    1$:
        ld  a, (hl)         ; flags
        rra
        jr  nc, 3$          ; inactive
        ld  a, c
        cp  a, b
        jr  z, 3$           ; the shot itself
        ld  e, (hl)         ; flags (e is the stride's low byte: restored)
        dec hl
        ld  a, (hl)         ; type
        inc hl
        cp  a, #2
        jr  nz, 2$
        bit 2, e            ; enemy: only while on screen
        jr  nz, 17$
        jr  13$
    2$:
        dec a
        jr  nz, 13$         ; not a projectile
        bit 4, e
        jr  z, 16$          ; hostile shot
    13$:
        ld  e, #28
    3$:
        inc c
        bit 5, c            ; j reached 32 (it only counts up from < 32)
        jr  nz, 9$
        add hl, de
        jr  1$
    16$:
        dec hl              ; 6$ wants hl on the slot base
        jp  6$
    17$:
        dec hl              ; 7$ wants hl on the slot base
        jp  7$
    8$:
        ld  a, c
        ret
    9$:
        ld  a, #0xFF
        ret
    7$:                     ; enemy: the giant / Hexa body is always a candidate
        ld  a, (_large_boss_index)
        cp  a, c
        jr  z, 8$
        ld  a, (_hexa_boss_active)
        or  a, a
        jr  z, 6$
        ld  a, (_hexa_core_entity)
        cp  a, c
        jr  z, 8$
    6$:                     ; overlap test; hl = slot, c = j, b = skip
        push bc
        push hl
        ld  de, #25
        add hl, de
        ld  b, (hl)         ; b = hitbox (w << 4 | h)
        pop hl
        push hl
        inc hl
        inc hl
        inc hl
        ld  e, (hl)
        inc hl
        ld  d, (hl)         ; de = x
        ld  hl, #(_shot_right + 1)
        ld  a, (hl)
        xor a, #0x80
        ld  c, a
        dec hl
        ld  a, d
        xor a, #0x80
        ld  d, a            ; de = x, sign-flipped
        ld  a, e
        sub a, (hl)
        ld  a, d
        sbc a, c
        jp  nc, 5$          ; shot_right <= x
        ld  a, b
        swap a
        and a, #0x0F
        add a, e
        ld  e, a
        jr  nc, 10$
        inc d
    10$:                    ; de = x + w, sign-flipped
        ld  hl, #(_shot_sx + 1)
        ld  a, (hl)
        xor a, #0x80
        ld  c, a
        dec hl
        ld  a, (hl)
        sub a, e
        ld  a, c
        sbc a, d
        jp  nc, 5$          ; x + w <= shot_sx
        pop hl
        push hl
        ld  de, #7
        add hl, de
        ld  e, (hl)
        inc hl
        ld  d, (hl)         ; de = y
        ld  hl, #(_shot_bottom + 1)
        ld  a, (hl)
        xor a, #0x80
        ld  c, a
        dec hl
        ld  a, d
        xor a, #0x80
        ld  d, a
        ld  a, e
        sub a, (hl)
        ld  a, d
        sbc a, c
        jp  nc, 5$          ; shot_bottom <= y
        ld  a, b
        and a, #0x0F
        add a, e
        ld  e, a
        jr  nc, 11$
        inc d
    11$:
        ld  hl, #(_shot_sy + 1)
        ld  a, (hl)
        xor a, #0x80
        ld  c, a
        dec hl
        ld  a, (hl)
        sub a, e
        ld  a, c
        sbc a, d
        jp  nc, 5$          ; y + h <= shot_sy
        pop hl
        pop bc
        jp  8$
    5$:                     ; miss: next slot
        pop hl
        pop bc
        inc hl              ; back on the flags byte, stride restored
        ld  de, #28
        jp  3$
    __endasm;
}

// Next slot >= start that the cutting player shot `i` may act on; see
// cut_next_hit. 0xFF when none remain.
u8 combat_next_cut_candidate(u8 i, u8 start) BANKED {
    return cut_next_hit(start, i);
}

extern u8 shot_targets[MAX_ENTITIES];
extern u8 shot_list_n;

// Next index k into the ordinary-bullet target list (combat.c,
// combat_collect_targets) whose enemy is active and overlaps the shot box
// (exact SHOT_MISSES), or that is the giant/Hexa body. 0xFF when none
// remain. The spilled pair test in combat_resolve_ordinary cost ~800
// clocks per missed pair; this leaf keeps the walk in registers.
u8 combat_next_ordinary_hit(u8 k) BANKED {
    for (; k < shot_list_n; ++k) {
        u8 j = shot_targets[k];
        const entity_t *e = &entities[j];
        i16 v;
        if (!(e->flags & EF_ACTIVE)) continue;
        if ((hexa_boss_active && j == hexa_core_entity)
            || j == large_boss_index) return k;
        v = e->x;
        if (shot_right <= v) continue;
        if ((i16)(v + (u8)(e->hitbox >> 4)) <= shot_sx) continue;
        v = e->y;
        if (shot_bottom <= v) continue;
        if ((i16)(v + (u8)(e->hitbox & 0x0F)) <= shot_sy) continue;
        return k;
    }
    return 0xFF;
}

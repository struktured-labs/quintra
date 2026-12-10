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

// Next slot >= j, other than `skip`, that a cutting shot could act on at
// all: an active on-screen enemy or an active hostile (non-player) shot.
// 0xFF when none remain. Will-max Wolfkin walks this for every blade every
// frame; in C, SDCC kept the slot pointer on the stack and reloaded it for
// each field. Here it stays in HL. sdcccall(1): j in A, skip in E.
// Layout: type at +0, flags at +1, 28-byte entities (entity.h asserts).
typedef char cut_next_live_layout[(ENT_PROJECTILE == 1 && ENT_ENEMY == 2
    && EF_ACTIVE == 0x01 && EF_ON_SCREEN == 0x04 && EF_PLAYER_PROJ == 0x10
    && MAX_ENTITIES == 32 && sizeof(entity_t) == 28
    && offsetof(entity_t, type) == 0 && offsetof(entity_t, flags) == 1)
    ? 1 : -1];
static u8 cut_next_live(u8 j, u8 skip) __naked {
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
    1$:
        ld  a, c
        cp  a, b
        jr  z, 3$           ; the shot itself
        inc hl
        ld  e, (hl)         ; flags
        dec hl
        bit 0, e
        jr  z, 3$           ; inactive
        ld  a, (hl)         ; type
        cp  a, #2
        jr  nz, 2$
        bit 2, e            ; enemy: only while on screen
        jr  nz, 8$
        jr  3$
    2$:
        dec a
        jr  nz, 3$          ; not a projectile
        bit 4, e
        jr  z, 8$           ; hostile shot
    3$:
        inc c
        ld  a, c
        cp  a, #32
        jr  nc, 9$
        ld  a, l
        add a, #28
        ld  l, a
        jr  nc, 1$
        inc h
        jr  1$
    8$:
        ld  a, c
        ret
    9$:
        ld  a, #0xFF
        ret
    __endasm;
}

// Next slot >= start that the cutting player shot `i` may act on: an
// on-screen enemy or a hostile shot whose box overlaps (exact SHOT_MISSES),
// or the giant/Hexa body, whose own overlap test stays in combat.c.
// 0xFF when none remain. Kept as a small leaf so SDCC holds the walk in
// registers; see combat_scan_listed.
u8 combat_next_cut_candidate(u8 i, u8 start) BANKED {
    u8 j = start;
    while ((j = cut_next_live(j, i)) != 0xFF) {
        const entity_t *e = &entities[j];
        i16 v;
        if (e->type == ENT_ENEMY
            && (j == large_boss_index
                || (hexa_boss_active && j == hexa_core_entity))) return j;
        v = e->x;
        if (shot_right > v
            && (i16)(v + (u8)(e->hitbox >> 4)) > shot_sx) {
            v = e->y;
            if (shot_bottom > v
                && (i16)(v + (u8)(e->hitbox & 0x0F)) > shot_sy) return j;
        }
        ++j;
    }
    return 0xFF;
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

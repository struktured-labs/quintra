#pragma bank 38
// room_tick's hostile sweep (#1075), byte-for-byte the C loop it replaces:
//
//   for each slot i: skip unless EF_ACTIVE and type ENT_ENEMY; skip an
//   immortal Bubble (ai_data[0] == ENEMY_BUBBLE, ai_data[2] ==
//   ENEMY_AUX_BUBBLE_IMMORTAL); alive++; the first Stone Sentinel or hunt
//   target is the boss with max HP ai_data[6]; failing that, the first
//   Bellwarden (ENEMY_DREAD_BELL, ai_data[2] == ENEMY_AUX_BELLWARDEN) is the
//   boss with max 0.
//
// SDCC stepped a 28-byte pointer and spilled it every slot: ~9.6k clocks a
// pass in the stage-4 arena, from bank 1, which has no room for asm. Here
// one far call walks the table with the entity pointer in HL.
#include <gb/gb.h>
#include <stddef.h>
#include "core/types.h"
#include "game/entity.h"
#include "game/dungeon_director.h"
#include "game/room_sweep.h"
#include "content.h"

u8 room_sweep_boss_i, room_sweep_boss_max;

typedef char room_sweep_layout[(offsetof(entity_t, type) == 0
    && offsetof(entity_t, flags) == 1 && offsetof(entity_t, ai_data) == 17
    && sizeof(entity_t) == 28 && MAX_ENTITIES == 32 && ENT_ENEMY == 2
    && EF_ACTIVE == 0x01 && ENEMY_BUBBLE == 44 && ENEMY_STONE_SENTINEL == 1
    && ENEMY_DREAD_BELL == 20 && ENEMY_AUX_BUBBLE_IMMORTAL == 0xB7
    && ENEMY_AUX_BELLWARDEN == 0xB1 && ENCOUNTER_HUNT == 6) ? 1 : -1];

u8 room_enemy_sweep(void) BANKED __naked {
    __asm
        ld  a, #0xFF
        ld  (_room_sweep_boss_i), a
        xor a, a
        ld  (_room_sweep_boss_max), a
        ld  a, (_room_encounter_kind)
        cp  a, #6                   ; ENCOUNTER_HUNT
        ld  a, #0xFF
        jr  nz, 31000$
        ld  a, (_room_encounter_target)
    31000$:
        ld  d, a                    ; d = hunt target, or 0xFF
        ld  e, #0                   ; e = found
        ld  bc, #0                  ; b = slot, c = alive
        ld  hl, #_entities
    31001$:                         ; hl = &entities[b]
        ld  a, (hl+)                ; type; hl = &flags
        cp  a, #2                   ; ENT_ENEMY
        jr  nz, 31009$
        bit 0, (hl)                 ; EF_ACTIVE
        jr  z, 31009$
        push hl
        ld  a, l
        add a, #16
        ld  l, a
        adc a, h
        sub a, l
        ld  h, a                    ; hl = &ai_data[0]
        ld  a, (hl)
        cp  a, #44                  ; ENEMY_BUBBLE
        jr  nz, 31002$
        inc hl
        inc hl
        ld  a, (hl-)                ; ai_data[2]
        dec hl
        cp  a, #0xB7                ; immortal: not a hostile
        jr  z, 31008$
    31002$:
        inc c                       ; alive++
        ld  a, e
        or  a, a
        jr  nz, 31008$              ; boss already found
        ld  a, (hl)
        cp  a, #1                   ; ENEMY_STONE_SENTINEL
        jr  z, 31004$
        ld  a, b
        cp  a, d                    ; the hunt target
        jr  z, 31004$
        ld  a, (hl+)
        cp  a, #20                  ; ENEMY_DREAD_BELL
        jr  nz, 31008$
        inc hl
        ld  a, (hl)                 ; ai_data[2]
        cp  a, #0xB1                ; ENEMY_AUX_BELLWARDEN
        jr  nz, 31008$
        ld  a, b
        ld  (_room_sweep_boss_i), a
        ld  e, #1
        jr  31008$
    31004$:
        ld  a, l
        add a, #6
        ld  l, a
        adc a, h
        sub a, l
        ld  h, a
        ld  a, (hl)                 ; ai_data[6]: remembered max HP
        ld  (_room_sweep_boss_max), a
        ld  a, b
        ld  (_room_sweep_boss_i), a
        ld  e, #1
    31008$:
        pop hl
    31009$:                         ; hl = &flags: on to the next slot
        ld  a, l
        add a, #27
        ld  l, a
        jr  nc, 31010$
        inc h
    31010$:
        inc b
        ld  a, b
        cp  a, #32
        jr  nz, 31001$
        ld  a, c
        ret
    __endasm;
}

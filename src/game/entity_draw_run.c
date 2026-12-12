#pragma bank 30
// Register-only scan for the plain cases of the compact-room entity OAM
// allocator (entity_draw_all). It walks the rotated slot order from edr_i
// and places every plain 8x8 effect, ordinary player/enemy shot and plain
// small on-screen enemy (status tint included) exactly as the general path
// would, stopping at the
// first active slot that needs the general C path. The caller handles that
// one slot and calls again, so OAM order is unchanged.
//
// SDCC kept ~20 live values in the general loop and spilled the entity
// pointer on every field access: ~1k clocks per plain sprite. The scan
// itself was then ~1.3k T for a plain enemy (13 id compares, push/pop field
// reads); #924 cut the whole walk by ~23% (claw 0: 27.3k -> 21.0k T a loop).
// The loop label is the function's first instruction, so a profiler that
// counts entries sees one "call" per slot, not per C call.
//
// In:  edr_i (first logical index), edr_rot (anim rotation), edr_oam.
// Out: edr_oam advanced; edr_i = index needing the general path, or 32.
#include <gb/gb.h>
#include "core/types.h"
#include "game/entity.h"
#include "game/entity_draw_run.h"

u8 edr_i, edr_rot, edr_oam;

// status_palette() in game/status.c, indexed by QSTATUS_* (0..13). Kept in
// this bank so the scan can tint a status-afflicted small enemy itself
// instead of handing every such body to the general C path.
const u8 edr_status_pal[14] = {
    0, // NONE (not reached)
    7, // POISON
    4, // BURN
    3, // SLOW
    3, // STOP
    0, // BLIND
    6, // CONFUSION
    0, // MUTE
    4, // BRITTLE
    4, // BLEED
    6, // CURSE
    7, // REGEN
    5, // HASTE
    6, // INVERSION
};

// Enemy ids the scan hands to the general path (#924): Stone Sentinel 1,
// Orc 4, Bomber 6, Warlock 8, Cinder Maw 14, Facet Ram 33, Stage Reaper 34,
// Veil Magus 35, Hex Walker 36, Vault Hand / Bane Brute 37-38, Zag Dart 39,
// Fuse Hurler 41. Ids 45 and up (lane-13 odd bodies) are general too. One
// load replaces the thirteen compares every plain enemy used to walk.
const u8 edr_enemy_general[45] = {
    0,1,0,0,1,0,1,0,1,0, 0,0,0,0,1,0,0,0,0,0,
    0,0,0,0,0,0,0,0,0,0, 0,0,0,1,1,1,1,1,1,1,
    0,1,0,0,0
};

// Each slot keeps the entity base in DE: a field is one ld hl,#off; add hl,de
// instead of push/offset/pop, and shadow_OAM is 256-aligned (OAM DMA
// source), so a cell address is ld h,#>shadow_OAM; ld l,oam*4.
void entity_draw_run(void) BANKED __naked {
    __asm
    11100$:                         ; loop
        ld  a, (_edr_i)
        cp  a, #32
        ret nc
        ld  b, a
        ld  a, (_edr_rot)
        add a, b
        and a, #31
        ld  c, a                    ; c = slot
        ld  l, a                    ; hl = entities + slot * 28
        ld  h, #0
        ld  d, h
        ld  e, l
        add hl, hl
        add hl, de
        add hl, hl
        add hl, de
        add hl, hl
        add hl, hl
        ld  de, #_entities
        add hl, de
        ld  d, h
        ld  e, l                    ; de = e
        inc hl
        ld  a, (hl)                 ; flags
        bit 0, a
        jp  z, 11190$               ; inactive
        ld  b, a                    ; b = flags
        ld  a, (_serpent_tail_active)
        or  a, a
        jr  z, 11101$
        ld  a, (_serpent_head_index)
        cp  a, c
        jp  z, 11190$
    11101$:
        ld  a, (_cinder_pack_active)
        or  a, a
        jr  z, 11102$
        ld  a, (_cinder_boss_index)
        cp  a, c
        jp  z, 11190$
    11102$:
        ld  a, (de)                 ; type
        cp  a, #4                   ; ENT_FX
        jr  z, 11110$
        cp  a, #1                   ; ENT_PROJECTILE
        jr  z, 11120$
        cp  a, #2                   ; ENT_ENEMY
        ret nz                      ; anything else: general path
        bit 2, b                    ; EF_ON_SCREEN
        jp  z, 11190$               ; asleep: not drawn
        ld  hl, #24                 ; ai_data[7] hit flash
        add hl, de
        ld  a, (hl)
        or  a, a
        ret nz
        ld  a, (_room_return_echo_kind)
        cp  a, #4
        jr  c, 11103$
        ld  a, (_room_encounter_target)
        cp  a, c
        ret z
    11103$:
        ld  hl, #17                 ; ai_data[0] = enemy id
        add hl, de
        ld  a, (hl)
        cp  a, #45                  ; lane-13 odd bodies (16x16, bank 1)
        ret nc
        add a, #<(_edr_enemy_general)
        ld  l, a
        ld  a, #>(_edr_enemy_general)
        adc a, #0
        ld  h, a
        ld  a, (hl)
        or  a, a
        ret nz
        ; Plain small enemy. A status tints it on the 8-frame beat exactly
        ; as entity_draw_core.h does (status_enemy_palette_prop); off-beat
        ; and untinted bodies keep e->palette.
        ld  a, #<(_enemy_status_kind)
        add a, c
        ld  l, a
        ld  a, #>(_enemy_status_kind)
        adc a, #0
        ld  h, a
        ld  a, (hl)
        or  a, a                    ; QSTATUS_NONE == 0
        jr  z, 11110$
        ld  b, a                    ; b = kind
        ld  a, (_entity_anim_counter)
        and a, #8
        jr  z, 11110$
        ld  a, b
        ld  b, #0                   ; status_palette() default
        cp  a, #14                  ; QSTATUS_COUNT
        jr  nc, 11130$
        add a, #<(_edr_status_pal)
        ld  l, a
        ld  a, #>(_edr_status_pal)
        adc a, #0
        ld  h, a
        ld  b, (hl)
        jr  11130$
    11110$:                         ; plain: prop = palette
        ld  hl, #13
        add hl, de
        ld  b, (hl)
        jr  11130$
    11120$:                         ; projectile
        bit 7, b                    ; EF_BOSS_PROJECTILE
        ret nz
        ld  hl, #23                 ; ai_data[6] aux
        add hl, de
        ld  a, (hl-)
        cp  a, #0xF5                ; >= PROJ_AUX_HOOKSHOT
        ret nc
        dec hl
        ld  a, (hl)                 ; ai_data[4] vis flips
        and a, #3
        swap a
        add a, a                    ; FLIP_X->S_FLIPX, FLIP_Y->S_FLIPY
        ld  b, a
        ld  hl, #13
        add hl, de
        ld  a, (hl)
        or  a, b
        ld  b, a                    ; b = prop
    11130$:                         ; emit, de = e, b = prop
        ld  a, (_entity_oam_cap)
        ld  l, a
        ld  a, (_edr_oam)
        cp  a, l
        jr  nc, 11190$              ; OAM full: skip, as the C path
        ld  hl, #3                  ; +3 x
        add hl, de
        ld  a, (hl)
        ld  hl, #_room_camera_x
        sub a, (hl)
        add a, #8
        ld  c, a                    ; c = sx
        ld  hl, #7                  ; +7 y
        add hl, de
        ld  a, (hl)
        ld  hl, #_room_camera_y
        sub a, (hl)
        add a, #16                  ; a = sy
        ld  hl, #12                 ; +12 tile
        add hl, de
        ld  e, (hl)                 ; e = tile
        ld  d, a                    ; d = sy
        ld  a, (_edr_oam)
        ld  l, a
        inc a
        ld  (_edr_oam), a
        ld  a, l
        add a, a
        add a, a
        ld  l, a
        ld  h, #>(_shadow_OAM)
        ld  (hl), d
        inc l
        ld  (hl), c
        inc l
        ld  (hl), e
        inc l
        ld  (hl), b
    11190$:                         ; next
        ld  hl, #_edr_i
        inc (hl)
        jp  11100$
    __endasm;
}

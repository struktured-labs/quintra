#pragma bank 30
// Register-only scan for the plain cases of the compact-room entity OAM
// allocator (entity_draw_all). It walks the rotated slot order from edr_i
// and places, exactly as the general path would, every 8x8 effect, shot,
// pickup and on-screen enemy (status tint and hit flash included), every
// 16x16 enemy body and resident, and boss/hookshot shots (through
// boss_projectile_draw). It stops at the first active slot that needs the
// general C path: a return champion or cloaked Stone Sentinel
// (colossus_oam_draw), the Facet Ram (facet_ram_draw), or a roulette
// capsule (powerup_roulette_decorate). The caller handles that one slot and
// calls again, so OAM order is unchanged.
//
// SDCC kept ~20 live values in the general loop and spilled the entity
// pointer on every field access: ~1k clocks per plain sprite. The scan
// itself was then ~1.3k T for a plain enemy (13 id compares, push/pop field
// reads); #924 cut the whole walk by ~23% (claw 0: 27.3k -> 21.0k T a loop).
// Boss and hookshot shots are drawn from here too (#924): the scan calls
// boss_projectile_draw itself instead of returning to C for each one.
// Plain FX and 8x8 pickups carry OAM_CAP_LOW (attr bit 4, which CGB ignores)
// so oam_cap_apply may hide them on a crowded line (#1038). 16x16 actors
// (town residents) are never tagged.
// The loop label is the function's first instruction, so a profiler that
// counts entries sees one "call" per slot, not per C call.
//
// In:  edr_i (first logical index), edr_rot (anim rotation), edr_oam.
// Out: edr_oam advanced; edr_i = index needing the general path, or 32.
#include <gb/gb.h>
#include "core/types.h"
#include "game/entity.h"
#include "game/entity_draw_run.h"
#include "render/tiles.h"

// The pickup path's 16x16 range, written as literals in the assembly below
// (sub #208, cp #20): keep them in step with tiles.h (#2080).
typedef char big_actor_range_matches_asm[
    (SPR_TOWN_RESIDENT_BIG == 208 && SPR_BIG_ACTOR_END - SPR_TOWN_RESIDENT_BIG == 20) ? 1 : -1];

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

// How the scan draws each enemy id below 45 (#924), as enemy_is_big16 and
// entity_draw_core.h do: 0 an 8x8 body; 1 a 16x16 body from its corner
// (Orc 4, Bomber 6, Warlock 8, Cinder Maw 14, Stage Reaper 34, Vault Hand /
// Bane Brute 37-38); 2 a 16x16 body centred on the old 8x8 one (Veil Magus
// 35, Hex Walker 36, Zag Dart 39, Fuse Hurler 41); 3 the general C path
// (Facet Ram 33 has its own renderer); 4 the Stone Sentinel 1, a corner
// body unless its cloak is up (ai_data[3]), which colossus_oam_draw owns.
// Ids 45 and up (lane-13 odd bodies) are corner bodies with VRAM bank 1.
const u8 edr_enemy_kind[45] = {
    0,4,0,0,1,0,1,0,1,0, 0,0,0,0,1,0,0,0,0,0,
    0,0,0,0,0,0,0,0,0,0, 0,0,0,3,1,2,2,1,1,2,
    0,2,0,0,0
};

// Each slot keeps the entity base in DE: a field is one ld hl,#off; add hl,de
// instead of push/offset/pop, and shadow_OAM is 256-aligned (OAM DMA
// source), so a cell address is ld h,#>shadow_OAM; ld l,oam*4.
// The walk state lives in registers (b = slots left, c = slot, de = entity,
// stepped by 28 and wrapped at slot 32), so an inactive slot is a flag test
// and a step; edr_i is written only when the scan hands a slot to C (#924).
void entity_draw_run(void) BANKED __naked {
    __asm
        ld  a, (_edr_i)
        cp  a, #32
        ret nc
        ld  c, a
        ld  a, #32
        sub a, c
        ld  b, a                    ; b = slots left (32 - i)
        ld  a, (_edr_rot)
        add a, c
        and a, #31
        ld  c, a                    ; c = slot
        ld  l, a                    ; de = entities + slot * 28, once a call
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
        ld  e, l
    11100$:                         ; loop: b = left, c = slot, de = e
        ld  hl, #1
        add hl, de
        bit 0, (hl)                 ; EF_ACTIVE
        jr  nz, 11105$
    11199$:                         ; next slot
        dec b
        jr  z, 11198$
        inc c
        ld  hl, #28
        add hl, de
        ld  d, h
        ld  e, l
        bit 5, c                    ; slot 32: wrap to slot 0
        jr  z, 11100$
        ld  c, #0
        ld  de, #_entities
        jr  11100$
    11198$:                         ; walked every slot
        ld  a, #32
        ld  (_edr_i), a
        ret
    11197$:                         ; general path: hand this slot to C
        pop de
        pop bc
        ld  a, #32
        sub a, b
        ld  (_edr_i), a
        ret
    11105$:                         ; active
        ld  a, (hl)                 ; flags
        push bc
        push de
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
        jp  z, 11110$
        cp  a, #1                   ; ENT_PROJECTILE
        jp  z, 11120$
        cp  a, #3                   ; ENT_PICKUP
        jp  z, 11150$
        cp  a, #2                   ; ENT_ENEMY
        jr  nz, 11197$              ; anything else: general path
        bit 2, b                    ; EF_ON_SCREEN
        jp  z, 11190$               ; asleep: not drawn
        ld  a, (_room_return_echo_kind)
        cp  a, #4
        jr  c, 11103$
        ld  a, (_room_encounter_target)
        cp  a, c
        jr  z, 11197$               ; a return champion's cloak
    11103$:
        ld  hl, #17                 ; ai_data[0] = enemy id
        add hl, de
        ld  a, (hl)
        cp  a, #45                  ; lane-13 odd bodies (16x16, bank 1)
        jr  c, 11104$
        ld  a, #5                   ; kind 5: corner body, VRAM bank 1
        jr  11106$
    11104$:
        add a, #<(_edr_enemy_kind)
        ld  l, a
        ld  a, #>(_edr_enemy_kind)
        adc a, #0
        ld  h, a
        ld  a, (hl)
        cp  a, #3
        jr  c, 11106$
        jp  z, 11197$               ; Facet Ram: general path
        ld  hl, #20                 ; Stone Sentinel: ai_data[3] cloak
        add hl, de
        ld  a, (hl)
        or  a, a
        jp  nz, 11197$
        ld  a, #1
    11106$:
        ; A status tints the body on the 8-frame beat exactly as
        ; entity_draw_core.h does (status_enemy_palette_prop); off-beat
        ; and untinted bodies keep e->palette. a = draw kind across it.
        push af
        ld  hl, #13
        add hl, de
        ld  b, (hl)                 ; b = palette
        ld  a, #<(_enemy_status_kind)
        add a, c
        ld  l, a
        ld  a, #>(_enemy_status_kind)
        adc a, #0
        ld  h, a
        ld  a, (hl)
        or  a, a                    ; QSTATUS_NONE == 0
        jr  z, 11107$
        ld  l, a                    ; l = status kind
        ld  a, (_entity_anim_counter)
        and a, #8
        jr  z, 11107$
        ld  a, l
        ld  b, #0                   ; status_palette() default
        cp  a, #14                  ; QSTATUS_COUNT
        jr  nc, 11107$
        add a, #<(_edr_status_pal)
        ld  l, a
        ld  a, #>(_edr_status_pal)
        adc a, #0
        ld  h, a
        ld  b, (hl)
    11107$:
        ; #1990: this body gives back the n cells (1 or 4) kept for it, as
        ; enemy_cells(): entity_enemy_cells += n and entity_shot_cap =
        ; min(entity_shot_cap + n, entity_oam_cap). c is free here.
        pop af
        push af
        ld  c, #1
        or  a, a
        jr  z, 11109$
        ld  c, #4
    11109$:
        ld  hl, #_entity_enemy_cells
        ld  a, (hl)
        add a, c
        ld  (hl), a
        ld  hl, #_entity_shot_cap
        ld  a, (hl)
        add a, c
        ld  c, a
        ld  a, (_entity_oam_cap)
        cp  a, c
        jr  c, 11112$               ; past the cap: the cap
        ld  a, c
    11112$:
        ld  (hl), a
        pop af                      ; a = draw kind
        or  a, a
        jr  z, 11135$               ; 8x8 body
        cp  a, #5
        jr  nz, 11108$
        set 3, b                    ; odd body: VRAM bank 1
        ld  a, #1
    11108$:
        ld  c, a                    ; c = 1 corner, 2 centred
        jp  11160$
    11110$:                         ; plain FX / pickup: prop = palette
        ld  hl, #13
        add hl, de
        ld  b, (hl)
        set 4, b                    ; OAM_CAP_LOW: oam_cap hides it first (#1038)
        jr  11130$
    11120$:                         ; projectile
        bit 7, b                    ; EF_BOSS_PROJECTILE
        jr  nz, 11140$
        ld  hl, #23                 ; ai_data[6] aux
        add hl, de
        ld  a, (hl-)
        cp  a, #0xF5                ; >= PROJ_AUX_HOOKSHOT
        jr  nc, 11140$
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
        jr  11130$                  ; shots never flash
    11135$:                         ; 8x8 enemy, b = prop
        ld  a, (_entity_oam_cap)
        ld  l, a
        ld  a, (_edr_oam)
        cp  a, l
        jr  nc, 11190$              ; OAM full: skip, as the C path
        ld  hl, #24                 ; ai_data[7] hit flash
        add hl, de
        ld  a, (hl)
        or  a, a
        jr  z, 11131$
        dec (hl)                    ; the flash counts down while drawn
        bit 0, (hl)
        jr  nz, 11190$              ; odd: hidden this frame
        jr  11131$
    11130$:                         ; emit a shot, FX or pickup, de = e, b = prop
        ld  a, (_entity_shot_cap)   ; #1990: they yield to bodies (<= oam cap)
        ld  l, a
        ld  a, (_edr_oam)
        cp  a, l
        jr  nc, 11190$              ; OAM full: skip, as the C path
    11131$:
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
    11190$:                         ; done with an active slot
        pop de
        pop bc
        jp  11199$
    11140$:                         ; boss / hookshot shot (#924)
        ; boss_projectile_draw(e, edr_oam, sx, sy), called exactly as the
        ; general path calls it: banked, all four arguments on the stack,
        ; result in A. Nothing the general path does before that call
        ; differs for a projectile (no on-screen test, no OAM-cap test: the
        ; callee owns the cap), so this only skips the C round trip.
        ld  hl, #7                  ; +7 y
        add hl, de
        ld  a, (hl)
        ld  hl, #_room_camera_y
        sub a, (hl)
        add a, #16
        ld  b, a                    ; b = sy
        ld  hl, #3                  ; +3 x
        add hl, de
        ld  a, (hl)
        ld  hl, #_room_camera_x
        sub a, (hl)
        add a, #8
        ld  c, a                    ; c = sx
        push bc                     ; sx, sy
        ld  a, (_edr_oam)
        push af
        inc sp                      ; oam
        push de                     ; e
        ld  e, #b_boss_projectile_draw
        ld  hl, #_boss_projectile_draw
        call ___sdcc_bcall_ehl
        add sp, #5
        ld  (_edr_oam), a
        jr  11190$
    11150$:                         ; pickup
        ld  hl, #12                 ; +12 tile
        add hl, de
        ld  a, (hl)
        sub a, #208                 ; SPR_TOWN_RESIDENT_BIG
        cp  a, #20                  ; .. SPR_BIG_ACTOR_END: 16x16 resident
        jr  c, 11151$
        ld  hl, #17                 ; ai_data[0] = pickup kind
        add hl, de
        ld  a, (hl)
        cp  a, #28                  ; PICKUP_ROULETTE decorates in C
        jp  z, 11197$
        jp  11110$                  ; plain 8x8
    11151$:
        ld  hl, #13
        add hl, de
        ld  b, (hl)                 ; b = palette (pickups take no tint)
        ld  c, #3                   ; c = 3: pickup offsets, no flash
    11160$:                         ; 16x16, b = prop, c = 1/2/3, de = e
        ld  a, (_entity_oam_cap)
        ld  l, a
        ld  a, (_edr_oam)
        add a, #3
        cp  a, l
        jp  nc, 11190$              ; oam + 4 > cap: skip, as the C path
        bit 1, c
        jr  z, 11161$               ; corner enemy: may flash
        bit 0, c
        jr  nz, 11162$              ; pickup: never flashes
    11161$:
        ld  hl, #24                 ; ai_data[7] hit flash
        add hl, de
        ld  a, (hl)
        or  a, a
        jr  z, 11162$
        dec (hl)
        bit 0, (hl)
        jr  z, 11162$
        ld  a, (_edr_oam)           ; odd: the four cells park (Y, X = 0)
        ld  l, a
        add a, #4
        ld  (_edr_oam), a
        ld  a, l
        add a, a
        add a, a
        ld  l, a
        ld  h, #>(_shadow_OAM)
        xor a, a
        ld  b, #4
    11163$:
        ld  (hl+), a
        ld  (hl), a
        inc l
        inc l
        inc l
        dec b
        jr  nz, 11163$
        jp  11190$
    11162$:
        ld  hl, #3                  ; +3 x
        add hl, de
        ld  a, (hl)
        ld  hl, #_room_camera_x
        sub a, (hl)
        add a, #8
        bit 1, c
        jr  z, 11164$
        sub a, #4                   ; centred body or pickup: x - 4
    11164$:
        push af                     ; bx
        ld  hl, #7                  ; +7 y
        add hl, de
        ld  a, (hl)
        ld  hl, #_room_camera_y
        sub a, (hl)
        add a, #16
        bit 1, c
        jr  z, 11165$
        sub a, #4                   ; centred body: y - 4
        bit 0, c
        jr  z, 11165$
        sub a, #4                   ; pickup: y - 8
    11165$:
        ld  hl, #12                 ; +12 tile
        add hl, de
        ld  e, (hl)                 ; e = tile
        ld  d, a                    ; d = by
        pop af
        ld  c, a                    ; c = bx
        ld  a, (_edr_oam)
        ld  l, a
        add a, #4
        ld  (_edr_oam), a
        ld  a, l
        add a, a
        add a, a
        ld  l, a
        ld  h, #>(_shadow_OAM)
        ld  (hl), d                 ; t at (bx, by)
        inc l
        ld  (hl), c
        inc l
        ld  (hl), e
        inc l
        ld  (hl), b
        inc l
        ld  (hl), d                 ; t + 1 at (bx + 8, by)
        inc l
        ld  a, c
        add a, #8
        ld  (hl), a
        inc l
        inc e
        ld  (hl), e
        inc l
        ld  (hl), b
        inc l
        ld  a, d
        add a, #8
        ld  d, a
        ld  (hl), d                 ; t + 2 at (bx, by + 8)
        inc l
        ld  (hl), c
        inc l
        inc e
        ld  (hl), e
        inc l
        ld  (hl), b
        inc l
        ld  (hl), d                 ; t + 3 at (bx + 8, by + 8)
        inc l
        ld  a, c
        add a, #8
        ld  (hl), a
        inc l
        inc e
        ld  (hl), e
        inc l
        ld  (hl), b
        jp  11190$
    __endasm;
}

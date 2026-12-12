#pragma bank 38

#include <gb/gb.h>
#include <stddef.h>

#include "core/types.h"
#include "game/entity.h"
#include "game/hexa_boss.h"
#include "render/large_boss.h"
#include "game/combat_cut.h"

// Shot box of the current player shot (combat.c, combat_load_shot_box).
extern i16 shot_sx, shot_sy, shot_right, shot_bottom;
extern u8 shot_sx_b, shot_sy_b, shot_right_b, shot_bottom_b, shot_box_wide;

// Melee cut candidates (#925). A Will-max Wolfkin puts six or more cutting
// blades through combat_scan_listed every frame, and each one walked all
// 32 slots: the same blades, pickups and empty slots rejected again, the
// same eight bodies decoded again. The walk is now built once into this
// list: every slot a blade could act on, an active on-screen enemy or an
// active hostile (non-player) shot, in slot order, each with its box on
// the byte grid when it fits. Each blade then tests only the list.
//
// The list is exact while no slot changes. In the shot sweep a slot
// changes only through a parry, an applied hit, the sweep's own kills of
// a spent shot, or the Serpent's tail, and combat.c drops the list
// (cut_list_ok = 0) before each of those, then rebuilds it and resumes
// past the current slot: the same slots, in the same order, that the live
// walk reads. Positions cannot move without one of those events, so the
// cached boxes are the live boxes.
//
// Rows are 6 bytes: slot, kind, x, x + w, y, y + h. WRAM is full, so the
// rows borrow the flood queue's head (spawn_reach.h, SCRATCH_CUT_LIST);
// only the two counters own WRAM.
#define CUT_BYTE   0    // box cached on the byte grid
#define CUT_ALWAYS 1    // giant / Hexa body: its own overlap test in combat.c
#define CUT_SIGNED 2    // off the byte grid: signed 16-bit test, live
u8 cut_list_ok;
u8 cut_n;

// Layout the asm below assumes: type +0, flags +1, x +3, y +7, hitbox
// +25, 28-byte entities, 32 slots, 6-byte rows.
typedef char cut_collect_layout[(ENT_PROJECTILE == 1 && ENT_ENEMY == 2
    && EF_ACTIVE == 0x01 && EF_ON_SCREEN == 0x04 && EF_PLAYER_PROJ == 0x10
    && MAX_ENTITIES == 32 && sizeof(entity_t) == 28
    && offsetof(entity_t, type) == 0 && offsetof(entity_t, flags) == 1
    && offsetof(entity_t, x) == 3 && offsetof(entity_t, y) == 7
    && offsetof(entity_t, hitbox) == 25 && sizeof(ppos_t) == 2
    && CUT_ROW == 6) ? 1 : -1];

// x, y <= 240 with zero high bytes is the byte grid: x + w and y + h
// cannot wrap, so the byte compares give SHOT_MISSES' answer, as
// combat_shot_misses does in C.
static void cut_collect_rows(void) __naked {
    __asm
        xor a, a
        ld  (_cut_n), a
        ld  hl, #_entities
        ld  de, #(_reach_queue + 364)
        ld  c, #0           ; c = slot
    1$:
        inc hl
        ld  b, (hl)         ; flags
        dec hl
        bit 0, b
        jp  z, 7$           ; inactive
        ld  a, (hl)         ; type
        cp  a, #2
        jr  z, 2$
        dec a
        jp  nz, 7$          ; neither an enemy nor a shot
        bit 4, b
        jp  nz, 7$          ; a player shot
        jr  3$              ; a hostile shot
    2$:
        bit 2, b
        jp  z, 7$           ; an enemy off screen
        ld  a, (_large_boss_index)
        cp  a, c
        jr  z, 4$
        ld  a, (_hexa_boss_active)
        or  a, a
        jr  z, 3$
        ld  a, (_hexa_core_entity)
        cp  a, c
        jr  z, 4$
    3$:                     ; hl = slot base, de = row
        ld  a, c
        ld  (de), a         ; row[0] = slot
        inc de
        push hl
        push bc
        inc hl
        inc hl
        inc hl
        ld  a, (hl+)        ; x low
        ld  b, a
        ld  a, (hl+)        ; x high
        inc hl
        inc hl
        ld  c, (hl)         ; y low
        inc hl
        or  a, (hl)         ; x high | y high
        jr  nz, 5$
        ld  a, b
        cp  a, #241
        jr  nc, 5$
        ld  a, c
        cp  a, #241
        jr  nc, 5$
        ld  a, l            ; y high (+8) -> hitbox (+25)
        add a, #17
        ld  l, a
        jr  nc, 10$
        inc h
    10$:
        xor a, a
        ld  (de), a         ; row[1] = CUT_BYTE
        inc de
        ld  a, b
        ld  (de), a         ; row[2] = x
        inc de
        ld  a, (hl)
        swap a
        and a, #0x0F
        add a, b
        ld  (de), a         ; row[3] = x + w
        inc de
        ld  a, c
        ld  (de), a         ; row[4] = y
        inc de
        ld  a, (hl)
        and a, #0x0F
        add a, c
        ld  (de), a         ; row[5] = y + h
        inc de
        pop bc
        pop hl
        jr  6$
    5$:                     ; off the byte grid
        pop bc
        pop hl
        ld  a, #2           ; CUT_SIGNED
        jr  11$
    4$:
        ld  a, c
        ld  (de), a         ; row[0] = slot
        inc de
        ld  a, #1           ; CUT_ALWAYS
    11$:
        ld  (de), a         ; row[1]
        inc de
        inc de
        inc de
        inc de
        inc de
    6$:
        ld  a, (_cut_n)
        inc a
        ld  (_cut_n), a
    7$:
        ld  a, l            ; next slot
        add a, #28
        ld  l, a
        jr  nc, 12$
        inc h
    12$:
        inc c
        bit 5, c
        jp  z, 1$
        ret
    __endasm;
}

void combat_cut_collect(void) BANKED {
    cut_collect_rows();
    cut_list_ok = 1;
}

u8 combat_cut_collect_after(u8 j) BANKED {
    u8 k = 0;
    cut_collect_rows();
    cut_list_ok = 1;
    while (k < cut_n && CUT_SLOT(k) <= j) ++k;
    return k;
}

// Next row >= k that is not the shot `skip` and is giant/Hexa, off the
// byte grid, or a byte box the shot box overlaps. 0xFF when none remain.
// The shot box must be on the byte grid (shot_box_wide == 0).
// sdcccall(1): k in A, skip in E.
static u8 cut_next_byte(u8 k, u8 skip) __naked {
    k; skip;
    __asm
        ld  b, e            ; b = skip
        ld  c, a            ; c = k
        add a, a
        add a, c
        add a, a            ; 6k (k < 32)
        add a, #<(_reach_queue + 364)
        ld  e, a
        ld  a, #>(_reach_queue + 364)
        adc a, #0
        ld  d, a            ; de = row k
    1$:
        ld  a, (_cut_n)
        cp  a, c
        jr  z, 9$
        jr  c, 9$           ; k >= n
        ld  h, d
        ld  l, e
        ld  a, (hl+)        ; slot
        cp  a, b
        jr  z, 5$           ; the shot itself
        ld  a, (hl+)        ; kind
        or  a, a
        jr  nz, 8$          ; giant/Hexa or signed: the caller decides
        ld  a, (_shot_right_b)
        cp  a, (hl)
        jr  c, 5$
        jr  z, 5$           ; shot_right <= x
        inc hl
        ld  a, (_shot_sx_b)
        cp  a, (hl)
        jr  nc, 5$          ; x + w <= shot_sx
        inc hl
        ld  a, (_shot_bottom_b)
        cp  a, (hl)
        jr  c, 5$
        jr  z, 5$           ; shot_bottom <= y
        inc hl
        ld  a, (_shot_sy_b)
        cp  a, (hl)
        jr  nc, 5$          ; y + h <= shot_sy
    8$:
        ld  a, c
        ret
    5$:
        inc c
        ld  a, e
        add a, #6
        ld  e, a
        jr  nc, 1$
        inc d
        jr  1$
    9$:
        ld  a, #0xFF
        ret
    __endasm;
}

// SHOT_MISSES (combat.c) on the live body: the signed 16-bit test.
static u8 cut_misses_signed(const entity_t *e) {
    i16 v = e->x;
    if (shot_right <= v) return 1;
    if ((i16)(v + (u8)(e->hitbox >> 4)) <= shot_sx) return 1;
    v = e->y;
    if (shot_bottom <= v) return 1;
    if ((i16)(v + (u8)(e->hitbox & 0x0F)) <= shot_sy) return 1;
    return 0;
}

// Next list index >= k whose slot the cutting player shot `i` may act on:
// it overlaps the shot box (exact SHOT_MISSES), or it is the giant/Hexa
// body, whose own overlap test stays in combat.c. 0xFF when none remain.
// combat.c reads the slot with CUT_SLOT(k).
u8 combat_next_cut_candidate(u8 i, u8 k) BANKED {
    u8 *row;
    if (shot_box_wide) {
        // The shot box leaves the byte grid: every body tests signed.
        for (; k < cut_n; ++k) {
            row = &SCRATCH_CUT_LIST[(u8)(k * CUT_ROW)];
            if (row[0] == i) continue;
            if (row[1] == CUT_ALWAYS) return k;
            if (!cut_misses_signed(&entities[row[0]])) return k;
        }
        return 0xFF;
    }
    for (;;) {
        k = cut_next_byte(k, i);
        if (k == 0xFF) return 0xFF;
        row = &SCRATCH_CUT_LIST[(u8)(k * CUT_ROW)];
        if (row[1] != CUT_SIGNED || !cut_misses_signed(&entities[row[0]]))
            return k;
        ++k;
    }
}

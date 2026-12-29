#pragma bank 26
// Boss / heavy-B projectile OAM writer, split from boss_projectile_art.c
// (bank 15 had no room for the batched writer). Art and palettes stay there.
#include <gb/gb.h>
#include <stddef.h>
#include "game/boss_projectile.h"
#include "game/projectile.h"
#include "game/entity.h"
#include "game/enemy_odd.h"

// Batched OAM writer for one boss shot. C decides the cell layout once into
// bp_*; bp_emit streams y,x,tile,prop for each cell through one pointer.
// SDCC spilled every local of the old per-cell setter loop (~1.2 KB of
// stack shuffling); this keeps the per-cell cost to a few register moves.
static u8 bp_yx[8];
static u8 bp_t, bp_p, bp_n;
// #1243: a converging orb ring puts 8 identical orbs within a few pixels of
// one point: 8 OBJs on the same lines beside the stage-9 Colossus row, and
// the hardware dropped 1-2 of them anyway. Ring orbs sit in consecutive
// slots, so a one-cell shot whose cell would land within 2 px of the cell
// just drawn (shadow_OAM[oam - 1], this frame's build) with the same tile and
// attributes is drawn as nothing: it would overlap that orb exactly. A skip
// leaves oam where it was, so the next orb is judged against the last one
// kept. Draw only: hitboxes are untouched. The draw order rotates each
// frame, so which copy is kept rotates too. No WRAM (it is full).

static void bp_emit(u8 *p) __naked {
    p;  /* DE */
    __asm
        ld  h, d
        ld  l, e
        ld  de, #_bp_yx
        ld  a, (_bp_t)
        ld  b, a
        ld  a, (_bp_n)
        ld  c, a
    1$:
        ld  a, (de)
        inc de
        ld  (hl+), a
        ld  a, (de)
        inc de
        ld  (hl+), a
        ld  a, b
        inc b
        ld  (hl+), a
        ld  a, (_bp_p)
        ld  (hl+), a
        dec c
        jr  nz, 1$
        ret
    __endasm;
}

// 1 = north, 2 = south, by angle: one load instead of the lane compares.
static const u8 bpd_vlane[32] = {
    1,1,1,1,
    0,0,0,0, 0,0,0,0, 0,
    2,2,2,2,2,2,2,
    0,0,0,0, 0,0,0,0, 0,
    1,1,1
};

typedef char bpd_layout[(offsetof(entity_t, flags) == 1
    && offsetof(entity_t, sprite_tile) == 12
    && offsetof(entity_t, palette) == 13 && offsetof(entity_t, ai_data) == 17
    && EF_BOSS_PROJECTILE == 0x80
    && BOSS_SHAPE_SEED == 2 && BOSS_SHAPE_BOLT == 3
    && BOSS_SHAPE_CRESCENT == 4 && S_FLIPX == 0x20 && S_FLIPY == 0x40
    && PROJ_AUX_MORNINGSTAR == 0xF6 && PROJ_AUX_FUSE_BOMB == 0xF7
    && PROJ_AUX_ODD_SHOT == 0xF8) ? 1 : -1];

/* #924: SM83, reading the banked frame in place (e at SP+6, oam +8, x +9,
   y +10; the caller pops them), so no RAM moves. It was ~2.3k T of C per
   boss shot.
   Not a boss shot: morningstar / odd-shot / hookshot get the same frame
   re-pushed through the banked trampoline, and a fuse bomb is one 8x8 cell
   (none once OAM reaches entity_oam_cap).
   Boss shot: SEED and CRESCENT are four cells, BOLT two, anything else one,
   and a shot that does not fit under entity_oam_cap is skipped whole. aux
   (ai_data[5]) bits 3/4 flip X/Y. A BOLT or CRESCENT on a vertical lane
   uses the north-leading bank-1 glyph (208 / 210) and flips Y and swaps
   rows going south; a BOLT is then one column. Off-lane, a BOLT past angle
   16 or a CRESCENT in 1..15 mirrors X and swaps columns. The cells go out
   through bp_emit exactly as the C layout did. */
u8 boss_projectile_draw(entity_t *e, u8 oam, u8 x, u8 y) BANKED __naked {
    (void)e; (void)oam; (void)x; (void)y;
    __asm
        .globl b_morningstar_draw
        .globl _morningstar_draw
        .globl b_odd_shot_draw
        .globl _odd_shot_draw
        .globl b_hookshot_draw
        .globl _hookshot_draw
        ldhl sp, #6
        ld  a, (hl+)
        ld  e, a
        ld  d, (hl)             ; de = e
        ld  hl, #1
        add hl, de
        bit 7, (hl)             ; EF_BOSS_PROJECTILE
        jp  z, 30100$
        ld  hl, #21
        add hl, de
        ld  a, (hl)             ; shape = ai_data[4]
        ld  c, a
        cp  a, #2
        jr  z, 30001$
        cp  a, #4
        jr  z, 30001$
        cp  a, #3
        ld  b, #2
        jr  z, 30002$
        dec b
        jr  30002$
    30001$:
        ld  b, #4
    30002$:                     ; b = count
        ldhl sp, #8
        ld  a, (hl)             ; oam
        add a, b
        jp  c, 30090$
        ld  h, a
        ld  a, (_entity_shot_cap)
        cp  a, h
        jp  c, 30090$           ; oam + count > entity_shot_cap (#1990)
        ld  a, b
        ld  (_bp_n), a
        ld  hl, #22
        add hl, de
        ld  b, (hl)             ; aux = ai_data[5]
        ld  hl, #13
        add hl, de
        ld  a, (hl)             ; palette
        bit 3, b
        jr  z, 30003$
        or  a, #0x20
    30003$:
        bit 4, b
        jr  z, 30004$
        or  a, #0x40
    30004$:
        ld  (_bp_p), a
        ld  hl, #12
        add hl, de
        ld  a, (hl)
        ld  (_bp_t), a
        ld  a, (_bp_n)          ; #1243: a one-cell shot that would sit on
        dec a                   ; the cell just drawn (same tile and attr,
        jr  nz, 30010$          ; within 2 px) is drawn as nothing
        ldhl sp, #8
        ld  a, (hl)             ; oam
        or  a, a
        jr  z, 30010$
        dec a
        add a, a
        add a, a
        add a, #2
        ld  l, a
        ld  h, #>(_shadow_OAM)  ; hl = &cell[oam - 1].tile
        ld  a, (_bp_t)
        cp  a, (hl)
        jr  nz, 30010$
        inc l
        ld  a, (_bp_p)
        cp  a, (hl)
        jr  nz, 30010$
        dec l
        dec l
        ld  a, (hl-)            ; its x
        ld  b, (hl)             ; its y
        ldhl sp, #9
        sub a, (hl)             ; x
        add a, #2
        cp  a, #5               ; |dx| <= 2
        jr  nc, 30010$
        inc hl
        ld  a, b
        sub a, (hl)             ; y
        add a, #2
        cp  a, #5               ; |dy| <= 2
        jr  nc, 30010$
        ldhl sp, #8
        ld  a, (hl)             ; oam, unchanged
        ret
    30010$:
        ld  hl, #17
        add hl, de
        ld  a, (hl)
        and a, #31
        ld  b, a                ; b = angle
        ld  a, c
        cp  a, #3
        jr  z, 30005$
        cp  a, #4
        jr  nz, 30020$          ; no lane
    30005$:
        ld  a, b
        add a, #<(_bpd_vlane)
        ld  l, a
        ld  a, #>(_bpd_vlane)
        adc a, #0
        ld  h, a
        ld  a, (hl)
        or  a, a
        jr  z, 30020$
        ld  b, a                ; b = lane
        call 30080$             ; d=x0 e=x1 h=y0 l=y1
        ld  a, c
        cp  a, #3
        ld  a, #208
        jr  z, 30006$
        ld  a, #210
    30006$:
        ld  (_bp_t), a
        ld  a, (_bp_p)
        or  a, #0x08
        ld  (_bp_p), a
        ld  a, b
        cp  a, #2
        jr  nz, 30007$
        ld  a, (_bp_p)          ; south: flip Y, swap rows
        or  a, #0x40
        ld  (_bp_p), a
        ld  a, h
        ld  h, l
        ld  l, a
    30007$:
        ld  a, c
        cp  a, #3
        jr  nz, 30030$          ; crescent: the ordinary 2x2 order
        ld  e, d                ; bolt: one column, two rows
        ld  a, h
        ld  (_bp_yx + 0), a
        ld  a, d
        ld  (_bp_yx + 1), a
        ld  a, l
        ld  (_bp_yx + 2), a
        jr  30031$
    30020$:                     ; b = angle, c = shape
        call 30080$
        ld  a, c
        cp  a, #3
        jr  nz, 30021$
        ld  a, b
        cp  a, #17
        jr  c, 30030$
        jr  30022$
    30021$:
        cp  a, #4
        jr  nz, 30030$
        ld  a, b
        or  a, a
        jr  z, 30030$
        cp  a, #16
        jr  nc, 30030$
    30022$:
        ld  a, (_bp_p)          ; mirror X
        or  a, #0x20
        ld  (_bp_p), a
        ld  a, (_bp_n)
        cp  a, #2
        jr  c, 30030$
        ld  a, d
        ld  d, e
        ld  e, a
    30030$:                     ; [y0 x0][y0 x1][y1 x0][y1 x1]
        ld  a, h
        ld  (_bp_yx + 0), a
        ld  a, d
        ld  (_bp_yx + 1), a
        ld  a, h
        ld  (_bp_yx + 2), a
    30031$:
        ld  a, e
        ld  (_bp_yx + 3), a
        ld  a, l
        ld  (_bp_yx + 4), a
        ld  a, d
        ld  (_bp_yx + 5), a
        ld  a, l
        ld  (_bp_yx + 6), a
        ld  a, e
        ld  (_bp_yx + 7), a
        ldhl sp, #8
        ld  a, (hl)             ; oam
        ld  c, a
        add a, a
        add a, a
        ld  e, a
        ld  d, #>(_shadow_OAM)  ; 256-aligned (OAM DMA source)
        push bc
        call _bp_emit
        pop bc
        ld  a, (_bp_n)
        add a, c
        ret
    30080$:                     ; x at SP+11, y at SP+12 inside the call
        ldhl sp, #11
        ld  a, (hl+)
        ld  d, a
        add a, #8
        ld  e, a
        ld  a, (hl)
        ld  h, a
        add a, #8
        ld  l, a
        ret
    30090$:
        ldhl sp, #8
        ld  a, (hl)
        ret
    30100$:                     ; not a boss shot: by ai_data[6]
        ld  hl, #23
        add hl, de
        ld  a, (hl)
        cp  a, #0xF6
        jr  z, 30101$
        cp  a, #0xF8
        jr  z, 30102$
        cp  a, #0xF7
        jr  z, 30120$
        ldhl sp, #10
        ld  a, (hl-)            ; y
        ld  b, a
        ld  a, (hl-)            ; x
        ld  c, a
        ld  h, (hl)             ; oam
        ld  a, b
        push af
        inc sp
        ld  a, c
        push af
        inc sp
        ld  a, h
        push af
        inc sp
        push de
        ld  e, #b_hookshot_draw
        ld  hl, #_hookshot_draw
        call ___sdcc_bcall_ehl
        add sp, #5
        ret
    30101$:
        ldhl sp, #10
        ld  a, (hl-)            ; y
        ld  b, a
        ld  a, (hl-)            ; x
        ld  c, a
        ld  h, (hl)             ; oam
        ld  a, b
        push af
        inc sp
        ld  a, c
        push af
        inc sp
        ld  a, h
        push af
        inc sp
        push de
        ld  e, #b_morningstar_draw
        ld  hl, #_morningstar_draw
        call ___sdcc_bcall_ehl
        add sp, #5
        ret
    30102$:
        ldhl sp, #10
        ld  a, (hl-)            ; y
        ld  b, a
        ld  a, (hl-)            ; x
        ld  c, a
        ld  h, (hl)             ; oam
        ld  a, b
        push af
        inc sp
        ld  a, c
        push af
        inc sp
        ld  a, h
        push af
        inc sp
        push de
        ld  e, #b_odd_shot_draw
        ld  hl, #_odd_shot_draw
        call ___sdcc_bcall_ehl
        add sp, #5
        ret
    30120$:                     ; fuse bomb: one plain cell
        ldhl sp, #8
        ld  a, (_entity_shot_cap)
        ld  b, a
        ld  a, (hl+)            ; oam
        cp  a, b
        ret nc
        add a, a
        add a, a
        ld  c, a
        ld  a, (hl+)            ; x
        ld  b, a
        ld  a, (hl)             ; y
        ld  l, c
        ld  h, #>(_shadow_OAM)
        ld  (hl+), a
        ld  (hl), b
        inc l
        push hl
        ld  hl, #12
        add hl, de
        ld  a, (hl+)            ; tile
        ld  b, (hl)             ; prop = palette
        pop hl
        ld  (hl+), a
        ld  (hl), b
        ldhl sp, #8
        ld  a, (hl)
        inc a
        ret
    __endasm;
}

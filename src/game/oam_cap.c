#pragma bank 40
// At most 10 OBJs on a scanline that crosses the Colossus body (#1028).
//
// The hardware draws the first 10 OBJs (in OAM order) that touch a line and
// drops the rest. A large boss's body is a grid of 8x8 OBJs (6 across and
// 4 rows, or 4 across and 6 rows) at low OAM slots, so on its rows the hero,
// shots, bolts and pickups share only 10 - width places. In the stage-4
// spider fight lines reached 14 OBJs, and the same high slots (shots,
// bolts, FX) were the ones dropped every frame: permanently invisible.
//
// After the build, this pass charges every other visible OBJ to the body
// rows it overlaps (an 8x8 OBJ crosses at most two). The hero (OAM 0..3) is
// charged first and never hidden. The rest go in an order that rotates
// every frame; one that would push a row past 10 is hidden (y = 0) for this
// frame. So a crowded row flickers instead of losing the same sprites, and
// no line through the body holds more than 10. Counting by row rather than
// by line can hide one more OBJ than strictly needed; it costs about 16
// slot visits a frame instead of a sort (a per-line pass in C cost most of
// a frame, #1028).
//
// Only OAM changes: entity positions, hitboxes and damage are untouched.
// oam_cap_restore() puts each hidden y back before the next build, so a
// sprite some module writes once and leaves in OAM comes back.
#include <gb/gb.h>
#include "core/types.h"
#include "game/oam_cap.h"
#include "render/large_boss.h"

u8 oam_cap_hidden;
u8 oam_cap_hid_y[40];       // y of each OBJ hidden this build (0 = shown)
static u8 rot;
static u8 room_left[6];     // places left on each body row
static u8 by, rows;         // body top OAM y, body rows
static u8 cs_base, cs_s, cs_n;   // body's first slot; walk slot and count

void oam_cap_restore(void) BANKED {
    u8 i, y;
    u8 *h;
    u8 *o;
    if (!oam_cap_hidden) return;
    h = oam_cap_hid_y;
    o = (u8 *)shadow_OAM;
    for (i = 40; i; --i, ++h, o += 4) {
        y = *h;
        if (!y) continue;
        if (!*o) *o = y;
        *h = 0;
    }
    oam_cap_hidden = 0;
}

// The per-slot walk, in SM83 assembly: in C it cost ~15k cycles a frame
// (SDCC keeps every local on the stack), here about 2k.
//
// cap_chk: HL = &shadow_OAM[s].y, C = 1 for a hero slot (always kept).
// Charges the OBJ to the body rows it crosses (r0, and r1 when it straddles
// two); if it is not a hero slot and either row has no place left, hides it.
static void cap_walk(void) __naked {
    __asm
    ld  c, #1                       ; hero slots 0..3: charge, never hide
    ld  hl, #_shadow_OAM + 0
    call cap_chk
    ld  hl, #_shadow_OAM + 4
    call cap_chk
    ld  hl, #_shadow_OAM + 8
    call cap_chk
    ld  hl, #_shadow_OAM + 12
    call cap_chk
    ld  c, #0
00010$:
    ld  a, (_cs_s)
    add a, a
    add a, a
    add a, #<_shadow_OAM
    ld  l, a
    ld  a, #>_shadow_OAM
    adc a, #0
    ld  h, a
    call cap_chk
    ld  hl, #_cs_s                  ; next slot: wrap 40 -> 4, skip the body
    ld  a, (hl)
    inc a
    cp  a, #40
    jr  NZ, 00011$
    ld  a, #4
00011$:
    ld  b, a
    ld  a, (_cs_base)
    cp  a, b
    ld  a, b
    jr  NZ, 00012$
    add a, #24
    cp  a, #40
    jr  NZ, 00012$
    ld  a, #4
00012$:
    ld  (hl), a
    ld  hl, #_cs_n
    dec (hl)
    jr  NZ, 00010$
    ret

cap_chk:
    ld  a, (hl)                     ; y
    dec a
    cp  a, #159
    ret NC                          ; not on screen
    inc a
    ld  e, a                        ; e = y
    ld  a, (_by)
    ld  d, a
    ld  a, e
    sub a, d                        ; a = y - by
    jr  NC, 00020$
    cpl                             ; above the body top: a = by - y - 1
    cp  a, #7
    ret NC                          ; ends at or above the body
    ld  d, #0                       ; crosses row 0 only
    ld  b, #0
    jr  00022$
00020$:
    ld  b, a                        ; b = y - by
    srl a
    srl a
    srl a
    ld  d, a                        ; d = r0
    ld  a, (_rows)
    cp  a, d
    ret Z                           ; below the body
    ret C
    ld  a, b
    and a, #7
    ld  b, d
    jr  Z, 00022$                   ; row-aligned: one row
    inc b
    ld  a, (_rows)
    cp  a, b
    jr  Z, 00021$
    jr  NC, 00022$
00021$:
    ld  b, d                        ; r0 is the last row
00022$:
    push hl
    ld  a, #<_room_left
    add a, d
    ld  l, a
    ld  a, #>_room_left
    adc a, #0
    ld  h, a                        ; hl = &room_left[r0]
    ld  a, #<_room_left
    add a, b
    ld  e, a
    ld  a, #>_room_left
    adc a, #0
    ld  d, a                        ; de = &room_left[r1]
    ld  a, c
    or  a, a
    jr  NZ, 00023$                  ; hero: no check
    ld  a, (hl)
    or  a, a
    jr  Z, 00025$
    ld  a, (de)
    or  a, a
    jr  Z, 00025$
00023$:
    ld  a, (hl)
    or  a, a
    jr  Z, 00024$
    dec (hl)
00024$:
    ld  a, l
    cp  a, e
    jr  Z, 00026$                   ; one row
    ld  a, (de)
    or  a, a
    jr  Z, 00026$
    dec a
    ld  (de), a
00026$:
    pop hl
    ret
00025$:                             ; a row is full: hide this OBJ this frame
    pop hl
    ld  a, l
    sub a, #<_shadow_OAM
    srl a
    srl a                           ; slot
    add a, #<_oam_cap_hid_y
    ld  e, a
    ld  a, #>_oam_cap_hid_y
    adc a, #0
    ld  d, a
    ld  a, (hl)
    ld  (de), a                     ; oam_cap_hid_y[s] = y
    ld  (hl), #0
    ld  hl, #_oam_cap_hidden
    inc (hl)
    ret
    __endasm;
}

void oam_cap_apply(void) BANKED {
    u8 i, s, budget;
    if (!large_boss_oam_live) return;
    large_boss_oam_live = 0;
    if (LCDC_REG & LCDCF_OBJ16) return;             // 8x8 OBJs only
    cs_base = large_boss_oam_base;
    if (cs_base < OAM_CAP_PROTECTED || cs_base > 16) return;
    by = large_boss_oam_y;
    rows = large_boss_oam_rows;
    if (rows > 6) rows = 6;
    budget = (u8)(OAM_CAP_PER_LINE - large_boss_oam_w);
    for (i = 0; i < rows; ++i) room_left[i] = budget;
    // The 12 slots outside the hero and the body (4..base-1, base+24..39),
    // walked from a start that moves 5 places a build (5 is coprime to 12,
    // so every start comes round, and a slot at the back of one walk is
    // near the front a build or two later).
    rot = (u8)(rot + 5);
    if (rot >= 12) rot = (u8)(rot - 12);
    s = (u8)(OAM_CAP_PROTECTED + rot);
    if (s >= cs_base) s = (u8)(s + 24);
    cs_s = s;
    cs_n = 12;
    cap_walk();
}

#pragma bank 62   /* pinned: bank 40, its caller's, has no room */
// The line cap's second look (#1883). See oam_cap.h.
//
// oam_cap.c counts sprites in bands of 8 lines and keeps every two
// neighbouring bands together at 10. That is cheap and never lets an 11th
// sprite on a line, but it counts 16 lines as one: a 16x16 body puts both its
// rows in the count of any line beside it, though a line crosses only one. Two
// fists and the hero on one row came to 12 where the busiest line had 6, and
// every bullet there went undrawn: bullets that still hit.
//
// So before the walk, count the real lines the bands call full. In a crowded
// arena they nearly always fit, and the walk, the dearest part, is skipped.
// When one does not, the walk hides as before, and then each sprite whose
// eight lines all still have room is given back: enemies and shots first, then
// effects and pickups. The walk's round robin goes on choosing who is hidden
// first, so what truly does not fit still takes turns.
//
// Never at the price of a late build. One still open at VBlank shows the
// guard's older copy, without the last cells drawn (Wolfkin's scars went out
// for a frame each pass). The count takes 7 lines of LCD time, the walk 17 and
// the giving back 13, so a build that would only just make it goes without:
// oam_cap_late is 1, and it hides what the bands say.
#include <gb/gb.h>
#include "core/types.h"
#include "game/cinder_big.h"
#include "game/enemy_ai.h"
#include "game/oam_cap.h"
#include "game/spawn_reach.h"

// 237 bytes with LIST, live from oam_cap_fits to the end of the same
// oam_cap_end: SCRATCH_CUT_LIST's, which lives inside one shot sweep and never
// across a draw. TOPS[y] = the sprites whose top is at OAM y, from -14 to 175.
#define TOPS _reach_queue + 364 + 14

// One count a sprite, and the sums are left to the few candidates: counting
// every sprite on its eight lines cost Briar's crowded arena 0.1 frames a pass.
// In: the first and the last top to count (high and low byte); the first may
// be negative.
static void tops_count(u16 span) __naked {
    span;
    __asm
    ld  a, d
    ld  c, a                        ; c: the first top that counts
    add a, #14
    add a, #<(TOPS - 14)
    ld  l, a
    ld  a, #>(TOPS - 14)
    adc a, #0
    ld  h, a
    ld  a, e
    sub a, d
    inc a
    ld  e, a                        ; e: how many tops
    add a, #7
    rrca
    rrca
    rrca
    and a, #31
    ld  b, a
    xor a, a
00123$:
    .rept 8
    ld  (hl+), a
    .endm
    dec b
    jr  nz, 00123$
    ld  b, e
    ld  de, #_shadow_OAM
00124$:
    ld  a, (de)
    ld  l, a
    dec a
    cp  a, #159
    jr  nc, 00125$                  ; off screen
    inc a
    sub a, c
    cp  a, b
    jr  nc, 00125$                  ; no hidden sprite near
    ld  a, l
    add a, #<(TOPS)
    ld  l, a
    ld  a, #>(TOPS)
    adc a, #0
    ld  h, a
    inc (hl)
00125$:
    ld  a, e
    add a, #4
    ld  e, a
    cp  a, #160
    jr  nz, 00124$
    ret
    __endasm;
}

// 1 if none of these lines holds more than 10.
static u8 lines_fit(u16 lines) __naked {
    lines;
    __asm
    ld  a, e
    sub a, d
    inc a
    ld  b, a                        ; how many lines
    ld  a, d
    add a, #<(TOPS - 7)
    ld  l, a
    ld  a, #>(TOPS - 7)
    adc a, #0
    ld  h, a
    ld  e, l
    ld  d, h                        ; de: the top that leaves the window
    xor a, a
    .rept 8
    add a, (hl)
    inc hl
    .endm                           ; hl: the top that enters it
00150$:
    cp  a, #11
    jr  nc, 00152$
    add a, (hl)
    inc hl
    ld  c, a
    ld  a, (de)
    inc de
    cpl
    inc a
    add a, c
    dec b
    jr  nz, 00150$
    ld  a, #1
    ret
00152$:
    xor a, a
    ret
    __endasm;
}

// 1, and the sprite counted, if one with this y fits on its eight lines: line
// y + k holds the tops y + k - 7 .. y + k.
static u8 line_room(u8 y) __naked {
    y;
    __asm
    push bc
    add a, #<(TOPS - 7)
    ld  l, a
    ld  a, #>(TOPS - 7)
    adc a, #0
    ld  h, a
    ld  e, l
    ld  d, h                        ; de: the top that leaves the window
    xor a, a
    .rept 8
    add a, (hl)
    inc hl
    .endm                           ; hl: the top that enters it
    ld  b, #7
00130$:
    cp  a, #10
    jr  nc, 00132$
    add a, (hl)
    inc hl
    ld  c, a
    ld  a, (de)
    inc de
    cpl
    inc a
    add a, c
    dec b
    jr  nz, 00130$
    cp  a, #10
    jr  nc, 00132$
    ld  l, e
    ld  h, d                        ; de is at y now
    inc (hl)
    pop bc
    ld  a, #1
    ret
00132$:
    pop bc
    xor a, a
    ret
    __endasm;
}

// The hidden cells, by index, 255 after the last.
#define LIST _reach_queue + 564

// Take what the walk hid off the counts, list the cells from `first` on, and
// give back each that fits: the untagged ones, then the tagged ones. In
// assembly because in C it cost 20,000 cycles on an 18-sprite line, this 8,000.
static void give_back(u8 first) __naked {
    first;
    __asm
    ld  c, a
    ld  hl, #_oam_cap_hid_y
    ld  de, #LIST
    ld  b, #0
00140$:
    ld  a, (hl+)
    or  a, a
    jr  z, 00141$
    push hl
    add a, #<(TOPS)
    ld  l, a
    ld  a, #>(TOPS)
    adc a, #0
    ld  h, a
    dec (hl)
    pop hl
    ld  a, b
    cp  a, c
    jr  c, 00141$
    ld  (de), a
    inc de
00141$:
    inc b
    ld  a, b
    cp  a, #40
    jr  nz, 00140$
    ld  a, #255
    ld  (de), a
    ld  c, #0                       ; c: the tag of this pass
00142$:
    ld  de, #LIST
00143$:
    ld  a, (de)
    inc de
    cp  a, #255
    jr  z, 00146$
    push de
    ld  e, a
    add a, a
    add a, a
    add a, #3
    ld  l, a
    ld  h, #>(_shadow_OAM)
    ld  a, (hl)
    and a, #0x10                    ; OAM_CAP_LOW
    cp  a, c
    jr  nz, 00145$
    dec l
    dec l
    dec l
    push hl
    ld  a, e
    add a, #<(_oam_cap_hid_y)
    ld  l, a
    ld  a, #>(_oam_cap_hid_y)
    adc a, #0
    ld  h, a
    ld  a, (hl)
    or  a, a
    jr  z, 00144$                   ; given back in the first pass
    push hl
    ld  b, a
    call _line_room
    pop hl
    or  a, a
    jr  z, 00144$
    ld  (hl), #0
    pop hl
    ld  (hl), b
    ld  hl, #_oam_cap_hidden
    dec (hl)
    jr  00145$
00144$:
    pop hl
00145$:
    pop de
    jr  00143$
00146$:
    ld  a, c
    or  a, a
    ret nz
    ld  c, #0x10
    jr  00142$
    __endasm;
}

u8 oam_cap_late;
static u8 over;         // the last count found a line over 10

u8 oam_cap_fits(void) BANKED {
    // lines_pairs' first and last pair over 10: k is counters k and k + 1, the
    // first counter a guard, so it stands for the lines of band k: OAM y
    // 8k + 1 .. 8k + 8.
    u8 k0 = *(u8 *)0xFFF2, k1 = *(u8 *)0xFFF3;
    // 114..129: walk at once, if the walk is likely. Where the last count
    // fitted this one will too, and then there is no walk to be late with.
    oam_cap_late = over && (u8)(LY_REG - 114) < 16;
    if (oam_cap_late) return 0;
    k0 <<= 3;
    k1 <<= 3;
    // The walk hides only sprites of the bands on those pairs, tops 8k - 7 ..
    // 8k + 8, so with 7 more either way the counts serve oam_cap_exact too.
    tops_count(((u16)(u8)(k0 - 14) << 8) | (u8)(k1 + 15));
    over = !lines_fit(((u16)(u8)(k0 + 1) << 8) | (u8)(k1 + 8));
    return !over;
}

void oam_cap_exact(void) BANKED {
    if ((u8)(LY_REG - 128) < 16) oam_cap_late = 1;      // 128..143
    if (oam_cap_late) return;
    // The Cinder pack hides whole bodies in turn (#1202), never half of one.
    give_back((cinder_pack_active && cinder_oam_limit == 40) ? cinder_oam_end : OAM_CAP_PROTECTED);
}

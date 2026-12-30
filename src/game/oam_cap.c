#pragma bank 40
// At most 10 OBJs on a scanline (#1028, #1038, #1145).
//
// The hardware draws the first 10 OBJs (in OAM order) that touch a line and
// drops the rest, the same high slots every frame: a shot or bolt there is
// permanently invisible. In the stage-4 spider fight the 6-wide body rows
// plus the hero, shots and boss bolts reached 14 OBJs on a line (#1028);
// an Ember Depths fight put 21 on one (#1038); the stage-6 Colossus fight
// 18 (#1145). After each build this pass hides, for that build only, the
// OBJs a crowded line has no room for, round robin, so a crowded line
// flickers through its sprites instead of losing the same ones. The art
// that matters most is never hidden (see "Every line" below).
//
// #1028 began as a separate per-row walk for the large-boss body
// (cap_boss); since #1145 the every-line pass covers those rows too, the
// body being drawn before the generic cells and so never hidden, and the
// row walk (~7k T a build in the spider fight) is gone.
//
// Only OAM changes: entity positions, hitboxes and damage are untouched.
// oam_cap_restore() puts each hidden y back before the next build, so a
// sprite some module writes once and leaves in OAM comes back.
#include <gb/gb.h>
#include "core/types.h"
#include "game/oam_cap.h"
#include "game/oam_guard.h"
#include "render/large_boss.h"
#include "game/picsean_vortex.h"
#include "game/will_maxfx.h"
#include "game/water_ride.h"
#include "game/enemy_new_ai.h"
#include "game/room.h"
#include "game/boss_bar.h"
#include "game/cinder_big.h"
#include "game/enemy_ai.h"
#include "game/late_miniboss.h"

u8 oam_cap_hidden;
u8 oam_cap_hid_y[40];       // y of each OBJ hidden this build (0 = shown)
u8 oam_cap_gen_lo, oam_cap_boss_lo, oam_cap_boss_hi;   // #1145, oam_cap.h

// #1166: the 40 hid_y bytes are read 8 to a step (~26 clocks each) and only a
// hidden one takes restore_one; the C loop paid ~5k clocks a build in the
// stage-4 arena, where the cap hides on most builds.
static void restore_one(void) __naked {
    // In: hl = &oam_cap_hid_y[i] + 1, a = its y (nonzero). Keeps hl.
    __asm
    ld  c, a                        ; y
    dec hl
    xor a, a
    ld  (hl+), a                    ; hid_y[i] = 0
    push hl
    ld  a, l
    sub a, #<(_oam_cap_hid_y + 1)
    add a, a
    add a, a
    ld  l, a                        ; 4i
    ld  h, #>_shadow_OAM
    ld  a, (hl+)
    or  a, a
    jr  nz, 00111$                  ; the slot was drawn again
    ld  a, (hl-)
    or  a, a
    jr  z, 00111$                   ; x == 0: parked since (see below)
    ld  (hl), c                     ; put the y back
00111$:
    pop hl
    ret
    __endasm;
}

static void restore_all(void) __naked {
    __asm
    ld  hl, #_oam_cap_hid_y
    ld  b, #5                       ; 5 x 8 slots (bank 40 has no room for 40)
00112$:
    .rept 8
    ld  a, (hl+)
    or  a, a
    call nz, _restore_one
    .endm
    dec b
    jr  nz, 00112$
    ret
    __endasm;
}

// Puts back each y the last build hid. A slot whose y is no longer 0 was
// drawn again; x == 0 means a later draw parked it (move_sprite(i, 0, 0)),
// so it holds nothing to put back (a hit-stop draw between builds).
void oam_cap_restore(void) BANKED {
    if (!oam_cap_hidden) return;
    restore_all();
    oam_cap_hidden = 0;
}

// --- Every line (#1038, #1145) ----------------------------------------
//
// Away from a boss body the crowding is bodies, shots and effects: an Ember
// Depths fight put 18 impact sparks on one line (21 OBJs), and the stage-6
// Colossus fight put 18 on a line with its 4-wide body, two 16x16 bodies,
// bolts and the hero. The hardware draws the first 10 by OAM index and drops
// the rest, the same high slots every frame.
//
// Counting is by 8-line bands of OAM y: an OBJ is charged once, to band
// (y - 1) >> 3, and covers that band and the next. So a line in band j holds
// at most top[j - 1] + top[j] OBJs, and keeping every such pair <= 10 keeps
// every line <= 10. The counters live in free HRAM (a zero guard band each
// side), where a charge is three one-byte instructions.
//
// lines_scan charges every on-screen OBJ, and nothing else: it runs on
// every build. Only when a pair passes 10 does the walk run. It takes off
// the tagged OBJs (FX and 8x8 pickups, OAM_CAP_LOW) in the generic entity
// pass's cells, then that pass's enemies, shots and bolts on lines still
// over (the mid tier), and adds the mid tier back, then the tagged, each
// round robin from the first one the last build hid. One whose pairs have
// no room is hidden (y = 0, put back by oam_cap_restore). A grid body is
// charged row by row first (grid_fix). The Cinder pack's Kilnbacks, drawn
// before the generic pass, are a tier of their own (#1202, below). Never
// hidden: the hero (OAM 0..3), a Colossus body (oam_cap_boss_lo..hi), the
// Cinder Rex, everything else drawn before the generic pass (large boss,
// Hexa limbs, the boss bar) and the fixed overlay cells while they are live.
//
// #1038 ran the pass only while the loop pass still fit in a frame. The
// crowded fights overrun a frame anyway, so it almost never ran where it
// was needed (#1145). It now runs on every build: a build with no line
// over pays the scan (~4k T with 40 OBJs on screen), a crowded one ~8-10k.
u8 oam_cap_lines_off;
static u8 oc_low[40];       // tagged slots, as shadow_OAM offsets (slot * 4)
static u8 oc_low_n, oc_s, oc_over;   // oc_s: the low tier's oc_ms
extern u8 entity_oam_high;
extern u8 entity_oam_top;   // entity.h

// HRAM 0xFFC0..0xFFD5: guard, bands 0..19, guard; 0xFFD6..0xFFF1 is
// oc_mid and 0xFFF2..0xFFFE the walk's scalars (#1145). 0xFF9E..0xFFBF is
// oam_guard's state and DMA routine; 0xFF9D the boss bar's turn (#1229);
// nothing else uses HRAM above 0xFF92.
static void lines_scan(void) __naked {
    __asm
    xor a, a
    ld  c, #0xC0
    .rept 22
    ldh (c), a
    inc c
    .endm
    ld  d, a                        ; d: a band reached 6 (a pair may pass 10)
    oc_i = 0
    .rept 40
    ld  a, (_shadow_OAM + oc_i * 4)
    dec a
    cp  a, #159
    jr  nc, . + 18                  ; y 0 or >= 160: off screen
    rrca
    rrca
    rrca
    and a, #31
    add a, #0xC1                    ; guard + band
    ld  c, a
    ldh a, (c)
    inc a
    ldh (c), a
    cp  a, #6
    jr  c, . + 3
    ld  d, a
    oc_i = oc_i + 1
    .endm
    ld  a, d
    ld  (_oc_over), a
    ret
    __endasm;
}

// oc_over = 1 if some pair of neighbouring bands holds more than 10;
// oc_k0 / oc_k1: the first and last such pair, as HRAM offsets from 0xFFC0.
static void lines_pairs(void) __naked {
    __asm
    ld  hl, #0xFFC0
    ld  b, #21
00050$:
    ld  a, (hl+)
    add a, (hl)
    cp  a, #11
    jr  nc, 00051$
    dec b
    jr  nz, 00050$
    xor a, a
    ld  (_oc_over), a               ; no pair over 10
    ret
00051$:
    ld  a, l
    sub a, #0xC1
    ld  (0xFFF2), a                 ; the first pair over
    ld  hl, #0xFFD5
00052$:                             ; the last, from the bottom up (it exists)
    ld  a, (hl-)
    add a, (hl)
    cp  a, #11
    jr  c, 00052$
    ld  a, l
    sub a, #0xC0
    ld  (0xFFF3), a
    ld  a, #1
    ld  (_oc_over), a
    ret
    __endasm;
}

// The OBJs the walk may hide, in two lists: oc_mid (enemies, shots and
// bolts the generic entity pass drew) and oc_low (FX and pickups, tagged).
// oc_lp / oc_ln: the list being walked and its length.
// oc_mid holds at most 28 cells (4..31), in free HRAM after the bands
// (0xFFD6..0xFFF1): WRAM is at its stack floor.
#define oc_mid ((u8 *)0xFFD6)
// The line pass's scalars live in free HRAM after oc_mid (0xFFF2..0xFFFE):
// WRAM is at its stack floor.
#define oc_k0    (*(u8 *)0xFFF2)   // first and last pair over 10 (lines_pairs;
                                   // grid_fix's w and rows before it)
#define oc_k1    (*(u8 *)0xFFF3)
#define oc_yr    ((u8 *)0xFFF4)    // y - 1 of the OBJs on a pair over 10
#define oc_c0    (*(u8 *)0xFFF6)   // the cells a take walks, as offsets; the
                                   // walk's start cell; grid_fix's first cell
#define oc_c1    (*(u8 *)0xFFF7)
#define oc_first (*(u8 **)0xFFF8)  // add_seg: the first entry it hid
#define oc_mid_n (*(u8 *)0xFFFA)
#define oc_ln    (*(u8 *)0xFFFB)   // lines_take / add_seg: the list, its length
#define oc_lp    (*(u8 **)0xFFFC)
#define oc_ms    (*(u8 *)0xFFFE)   // mid tier: the first cell hidden last time

// Take the listed OBJs off their bands.
static void lines_take(void) __naked {
    __asm
    ld  a, (0xFFFB)
    or  a, a
    ret z
    ld  b, a
    ld  hl, #0xFFFC
    ld  a, (hl+)
    ld  e, a
    ld  d, (hl)
00060$:
    ld  a, (de)
    inc de
    ld  l, a
    ld  h, #>_shadow_OAM
    ld  a, (hl)                     ; y: its band
    dec a
    rrca
    rrca
    rrca
    and a, #31
    add a, #0xC1
    ld  l, a
    ld  h, #0xFF
    dec (hl)
    dec b
    jr  nz, 00060$
    ret
    __endasm;
}

// Add oc_ln listed OBJs back, from oc_lp on; one whose pairs have no room
// is hidden (y = 0) for this build.
static void add_seg(void) __naked {
    __asm
    ld  a, (0xFFFB)
    or  a, a
    ret z
    ld  b, a
    ld  hl, #0xFFFC
    ld  a, (hl+)
    ld  h, (hl)
    ld  l, a
00090$:
    ld  a, (hl+)                    ; the cell
    push hl
    ld  l, a
    ld  h, #>_shadow_OAM
    ld  a, (hl)
    ld  e, a                        ; e = y
    dec a
    rrca
    rrca
    rrca
    and a, #31
    add a, #0xC1                    ; guard + band
    ld  c, a
    dec c
    ldh a, (c)
    inc c
    ld  d, a
    ldh a, (c)
    add a, d
    cp  a, #10
    jr  nc, 00091$                  ; the pair above has no room
    inc c
    ldh a, (c)
    dec c
    ld  d, a
    ldh a, (c)
    add a, d
    cp  a, #10
    jr  nc, 00091$                  ; the pair below has no room
    ldh a, (c)
    inc a
    ldh (c), a                      ; shown
    jr  00092$
00091$:
    ld  (hl), #0                    ; hidden this build
    ld  a, l
    srl a
    srl a
    add a, #<_oam_cap_hid_y
    ld  l, a
    ld  a, #>_oam_cap_hid_y
    adc a, #0
    ld  h, a
    ld  (hl), e                     ; oam_cap_hid_y[slot] = y
    ld  hl, #_oam_cap_hidden
    inc (hl)
    pop hl                          ; the first one hidden: the next start
    push hl
    ld  a, (0xFFF9)
    or  a, a
    jr  nz, 00092$
    dec hl
    ld  a, l
    ld  (0xFFF8), a
    ld  a, h
    ld  (0xFFF9), a
00092$:
    pop hl
    dec b
    jr  nz, 00090$
    ret
    __endasm;
}

// A grid body (a Colossus, the large boss) is rows of OBJs 8 apart. Charged
// one by one, two rows fall in every pair of bands, though a line crosses
// only one: the 6-wide spider would leave no room on its rows at all.
// grid_fix takes each on-screen group of w cells off its bands and
// charges w to every other band over the body's span
// (its least to greatest y) instead, so each pair on it holds w once (and
// at most one band below it, w too many). #1263: a row need not share one
// y. The stage-9 Colossus staggers its bottom row (y 80/81, bands 9/10):
// undoing w from the first cell's band alone took 4 off band 9 where 2
// were charged, and 11 OBJs on line 60 passed the cap. A cell off the row
// y now moves its undo to its own band; a cell on it costs one compare
// (a walk of every cell's band cost the stage-4 arena 0.03 frames a pass).
// In: oc_c0 the body's first cell (shadow_OAM offset), 0xFFF2 its width w,
// 0xFFF3 its rows. Uses 0xFFF4/5 for its top and bottom y. All
// are free until low_take and lines_pairs.
static void grid_fix(void) __naked {
    __asm
    // Duskharrow packs the hem into earlier blank cells (#1495).
    // Even the leading cells of successive groups can go backwards.
    xor a, a
    ld  (0xFFF5), a                 ; bottom
    ld  a, #160
    ld  (0xFFF4), a                 ; top: none yet
    ld  a, (0xFFF3)
    ld  d, a
    ld  a, (0xFFF6)
    ld  l, a
    ld  h, #>_shadow_OAM
00320$:
    ld  a, (hl)
    ld  b, a                        ; the row y
    dec a
    cp  a, #159
    jr  nc, 00322$                  ; off screen: not charged
    rrca
    rrca
    rrca
    and a, #31
    add a, #0xC1
    ld  c, a
    ld  a, (0xFFF2)
    ld  e, a
    ldh a, (c)
    sub a, e
    ldh (c), a                      ; the row charge, undone
    ld  a, (0xFFF4)
    cp  a, b
    jr  c, 00321$
    ld  a, b
    ld  (0xFFF4), a
00321$:
    ld  a, (0xFFF5)
    cp  a, b
    jr  nc, 00332$
    ld  a, b
    ld  (0xFFF5), a
00332$:
    dec e
    jr  z, 00328$                   ; a 1-wide row
00327$:                             ; the row's other cells
    inc l
    inc l
    inc l
    inc l
    ld  a, (hl)
    cp  a, b
    jr  nz, 00331$                  ; #1263: a cell on its own y
00326$:
    dec e
    jr  nz, 00327$
00328$:
    inc l
    inc l
    inc l
    inc l                           ; the next row
    dec d
    jr  nz, 00320$
    jr  00330$
00322$:
    ld  a, (0xFFF2)
    add a, a
    add a, a
    add a, l
    ld  l, a                        ; past the row
    dec d
    jr  nz, 00320$
    jr  00330$
00331$:
    push bc
    ld  b, a
    ldh a, (c)
    inc a
    ldh (c), a                      ; not the row band's after all
    ld  a, b
    dec a
    cp  a, #159
    jr  nc, 00325$                  ; off screen: never charged
    rrca
    rrca
    rrca
    and a, #31
    add a, #0xC1
    ld  c, a
    ldh a, (c)
    dec a
    ldh (c), a                      ; its own band's charge, undone
    ld  a, (0xFFF4)
    cp  a, b
    jr  c, 00329$                   ; top < y: kept
    ld  a, b
    ld  (0xFFF4), a
00329$:
    ld  a, (0xFFF5)
    cp  a, b
    jr  nc, 00325$                  ; bottom >= y: kept
    ld  a, b
    ld  (0xFFF5), a
00325$:
    pop bc
    jr  00326$
00330$:
    ld  a, (0xFFF4)
    cp  a, #160
    ret z                           ; all off screen
    dec a
    rrca
    rrca
    rrca
    and a, #31
    add a, #0xC1
    ld  c, a                        ; its first line band
    ld  a, (0xFFF5)
    add a, #6
    rrca
    rrca
    rrca
    and a, #31
    cp  a, #20
    jr  c, 00323$
    ld  a, #19
00323$:
    add a, #0xC1
    ld  b, a                        ; its last
    ld  a, (0xFFF2)
    ld  d, a
00324$:
    ldh a, (c)
    add a, d
    ldh (c), a                      ; w to every other band
    inc c
    inc c
    ld  a, b
    cp  a, c
    jr  nc, 00324$
    ret
    __endasm;
}

static void grid(u8 lo, u8 w, u8 rows) {
    oc_c0 = (u8)(lo << 2);
    *(u8 *)0xFFF2 = w; *(u8 *)0xFFF3 = rows;
    grid_fix();
}

// Lists in oc_low the on-screen tagged OBJs (FX, 8x8 pickups) in the cells
// [oc_c0, oc_c1) and takes each off its band. The generic pass rewrites
// every cell it draws, attributes included, so a tag there is this build's;
// one left in any other cell (CGB ignores the bit) is never read.
static void low_take(void) __naked {
    __asm
    ld  a, (_oc_low_n)              ; append (#1175: one call per segment)
    add a, #<_oc_low
    ld  e, a
    ld  a, #>_oc_low
    adc a, #0
    ld  d, a
    ld  a, (0xFFF7)
    ld  hl, #0xFFF6
    sub a, (hl)
    jr  z, 00079$                   ; no cells
    jr  c, 00079$
    rrca
    rrca
    and a, #63
    ld  b, a                        ; cells
    ld  a, (hl)
    add a, #3
    ld  l, a
    ld  h, #>_shadow_OAM            ; hl = the first cell's attributes
00070$:
    bit 4, (hl)
    jr  nz, 00072$                  ; tagged
00071$:
    inc l
    inc l
    inc l
    inc l
    dec b
    jr  nz, 00070$
00079$:
    ld  a, e
    sub a, #<_oc_low
    ld  (_oc_low_n), a
    ret
00072$:
    dec l
    dec l
    dec l
    ld  a, (hl)
    dec a
    cp  a, #159
    jr  nc, 00078$                  ; off screen
    ld  a, l
    ld  (de), a                     ; listed
    inc de
    ld  a, (hl)
    dec a
    rrca
    rrca
    rrca
    and a, #31
    add a, #0xC1
    ld  c, a
    ldh a, (c)
    dec a
    ldh (c), a                      ; taken off
00078$:
    inc l
    inc l
    inc l
    jr  00071$
    __endasm;
}

// Lists in oc_mid the on-screen, untagged OBJs in the cells [oc_c0, oc_c1)
// (shadow_OAM offsets) whose band is in a pair still over 10 once the FX
// and pickups (tagged) are off. The
// rest stay as drawn: their lines fit. Nothing is taken off here, so every
// OBJ on an over pair is judged by the same counts: taking each off as it
// was listed made the later ones on a line look fine, and the first one
// lost every build. The caller walks round the Colossus body and keeps the
// write cursor (an HRAM address) in oc_mid_n.
static void mid_take(void) __naked {
    __asm
    ld  a, (0xFFF6)
    ld  c, a                        ; c: this cell, as an offset
00080$:
    ld  a, (0xFFF7)
    cp  a, c
    ret z
    ret c                           ; past the end
    ld  l, c
    ld  h, #>_shadow_OAM
    ld  a, (hl)
    dec a                           ; y - 1
    ld  hl, #0xFFF4
    cp  a, (hl)
    jr  c, 00088$                   ; above the lines that are over
    inc hl
    cp  a, (hl)
    jr  nc, 00088$                  ; below them, or off screen
    ld  b, a
    ld  a, c                        ; tagged (FX, pickup): already off
    or  a, #3
    ld  l, a
    ld  h, #>_shadow_OAM
    bit 4, (hl)
    jr  nz, 00088$
    ld  a, b
    rrca                            ; its band
    rrca
    rrca
    and a, #31
    add a, #0xC1
    ld  l, a
    ld  h, #0xFF
    dec l                           ; only from a pair still over 10
    ld  a, (hl+)
    add a, (hl)
    cp  a, #11
    jr  nc, 00081$
    ld  a, (hl+)
    add a, (hl)
    dec l
    cp  a, #11
    jr  c, 00088$                   ; both pairs fit: it stays as drawn
00081$:
    ld  a, (0xFFFA)
    ld  l, a
    ld  h, #0xFF
    ld  (hl), c                     ; listed
    inc a
    ld  (0xFFFA), a
00088$:
    ld  a, c
    add a, #4
    ld  c, a
    jr  00080$
    __endasm;
}

// The index of the first entry of an ascending list at or after the cell
// oc_c0 (shadow_OAM offset), or 0 when none is: where a walk starts.
static u8 list_from(void) __naked {
    __asm
    ld  hl, #0xFFFC                 ; oc_lp
    ld  a, (hl+)
    ld  h, (hl)
    ld  l, a
    ld  a, (0xFFFB)                 ; oc_ln
    ld  b, a
    ld  a, (0xFFF6)                 ; oc_c0
    ld  c, a
    ld  e, #0
00200$:
    ld  a, (hl+)
    cp  a, c
    jr  nc, 00201$
    inc e
    dec b
    jr  nz, 00200$
    ld  e, #0                       ; none at or after it: from the front
00201$:
    ld  a, e
    ret
    __endasm;
}

// Walk one list round robin, from the first OBJ at or after the cell that
// was the first one hidden last time (*first), and note the first one this
// build hides there. A cell, not a list index: the list changes between
// builds as OBJs move and the generic pass rotates its slots. An empty or
// fully shown walk keeps the old cell.
static void walk(u8 *list, u8 n, u8 *first) {
    u8 start;
    if (!n) return;
    oc_lp = list; oc_ln = n; oc_c0 = *first;
    start = list_from();
    oc_first = 0;
    oc_lp = list + start; oc_ln = (u8)(n - start); add_seg();
    oc_lp = list; oc_ln = start; add_seg();
    if (oc_first) *first = *oc_first;
}

// The bracket of a guarded build (oam_guard.c): one banked call each side
// instead of two, which bank 1 has no room for (#1145).
void oam_cap_begin(void) BANKED {
    oam_guard_begin();
    oam_cap_restore();
}

void oam_cap_end(void) BANKED {
    oam_cap_apply();
    if (oam_cap_hidden) oam_cap_exact();   // #1883
    oam_guard_end();
}

// #1175: list the cells [a, b), ascending, as one or two takes around the
// hole [h0, h1) (the vortex arms or a Will MAX art's cels).
static void low_range(u8 a, u8 b) {
    if (a >= b) return;
    oc_c0 = (u8)(a << 2); oc_c1 = (u8)(b << 2); low_take();
}

// #1175: the cells the art draws, the vortex arms or a Will MAX art's
// cels, are cosmetic (their hits ride an inert carrier), so they join the
// FX tier whatever their attributes: listed and taken off like a tagged
// OBJ. The cells of a Colossus body [blo, bhi) are kept.
static void hole_take(u8 a, u8 b, u8 blo, u8 bhi) {
    u8 y, *band;
    for (; a < b; ++a) {
        if (a >= blo && a < bhi) continue;
        // An unlit cel leaves its cell to what the entity pass drew (#1736):
        // a Colossus body's cell there is still body, never hidden.
        if (will_maxfx_live && a >= WILL_MAXFX_OAM_LO
            && a >= oam_cap_boss_lo && a < oam_cap_boss_hi
            && !will_maxfx_oam[(u8)((u8)(a - WILL_MAXFX_OAM_LO) << 2)]) continue;
        y = shadow_OAM[a].y;
        if ((u8)(y - 1) >= 159) continue;               // off screen
        oc_low[oc_low_n++] = (u8)(a << 2);
        band = (u8 *)(0xFFC1 + (((u8)(y - 1) >> 3) & 31));
        --*band;
    }
}

// The first cell picsean_vortex_draw writes, by its own rule: a Will MAX
// art's cels at will_maxfx_oam_lo (32, or the corona's first cell above the
// entity pass's, #1681); the arms at 24, or 32 beside a Serpent
// or Cinder Rex body, and after the boss bar when it takes 24..27. The cap
// keeps the cells before it (a body, the bar). Bank 18 has no room to
// record it there.
// #1357: the Will MAX art is drawn over the Colossus body's last row when
// room_draw_overlays runs after the entity pass. The cap still charged and
// kept the body as a 4-row grid, a row no longer on screen, and the stage-9
// Void Lord fight (Wolfkin, Will MAX up) put 11 OBJs on a line. will_maxfx_draw
// copies its lit cells of will_maxfx_oam as they are, so equal cells mean the
// art is on top. An unlit one leaves the cell to its owner (#1736): with none
// lit the art is not on top of anything.
static u8 maxfx_on_top(void) {
    const u8 *s = will_maxfx_oam;
    const u8 *d = (const u8 *)&shadow_OAM[WILL_MAXFX_OAM_LO];
    u8 k = WILL_MAXFX_OAM_N, lit = 0;
    do {
        if (*s) {
            if (s[0] != d[0] || s[1] != d[1] || s[2] != d[2] || s[3] != d[3])
                return 0;
            lit = 1;
        }
        s += 4;
        d += 4;
    } while (--k);
    return lit;
}

static u8 arms_lo(void) {
    u8 o;
    if (will_maxfx_live) return will_maxfx_oam_lo;
    o = (serpent_tail_active || (cinder_pack_active && cinder_oam_limit < 40))
        ? 32 : PICSEAN_VORTEX_OAM_LO;
    if (boss_bar_on
        && (u8)(boss_bar_oam - o) < (u8)(PICSEAN_VORTEX_OAM_HI - o))
        o = (u8)(boss_bar_oam + 4);
    return o;
}

static void mid_range(u8 a, u8 b, u8 h0, u8 h1) {
    if (a >= b) return;
    if (h0 < h1 && a < h1 && b > h0) {
        if (a < h0) { oc_c0 = (u8)(a << 2); oc_c1 = (u8)(h0 << 2); mid_take(); }
        if (b > h1) { oc_c0 = (u8)(h1 << 2); oc_c1 = (u8)(b << 2); mid_take(); }
        return;
    }
    oc_c0 = (u8)(a << 2); oc_c1 = (u8)(b << 2); mid_take();
}

// --- The Cinder pack (#1202) ------------------------------------------
//
// The pack's Kilnbacks are 16x16 bodies, four cells each at OAM 4 up,
// before the generic pass, so the tiers above never hide them. The hero
// plus five Kilnbacks on one line is 12 OBJs, and the hardware dropped the
// same two cells on every frame for as long as the row held. While the pack
// is up and the Rex is not (cinder_oam_limit == 40: the Rex owns 16..39
// only in its own phase), the bodies are a tier between the enemies and
// shots and the FX: they go back after the enemies and shots and before the
// FX, whole bodies only, round robin from the first body the last build
// hid. Hiding k of n bodies a build moves the hidden run k bodies on each
// build, so no body is hidden for more than ceil(k / (n - k)) builds in a
// row: 1 with one body over, 2 up to three of five. The hero, the Rex,
// shots and bolts are never in this tier.
static u8 oc_pack_s;        // the first body hidden last build (cell offset)

static u8 *pack_band(u8 c) {
    u8 y = shadow_OAM[c].y;
    if ((u8)(y - 1) >= 159) return 0;                   // off screen
    return (u8 *)(0xFFC1 + (((u8)(y - 1) >> 3) & 31));
}

// A Kilnback's cells are two rows of two (cinder_draw_member), each row on
// one y. lines_scan charged each row to its band: two neighbouring bands,
// though no line crosses both rows. pack_take takes those charges off;
// pack_put charges the body as grid_fix does a Colossus row pair: 2 to the
// top row's band, and 2 two bands on when its 16 lines reach that far.
// pack_put charges d (2, or 0xFE to undo) and returns 1 when a pair it
// touches is over 10. Two bands on from band 18 or 19 is below the screen:
// no line there to charge.
static void pack_take(u8 c) {
    u8 *b;
    if ((b = pack_band(c))) *b -= 2;
    if ((b = pack_band((u8)(c + 2)))) *b -= 2;
}

static u8 pack_over(u8 *b, u8 d) {
    *b += d;
    return (u8)(b[-1] + b[0]) > OAM_CAP_PER_LINE
        || (u8)(b[0] + b[1]) > OAM_CAP_PER_LINE;
}

static u8 pack_put(u8 c, u8 d) {
    u8 *t = pack_band(c), *u = pack_band((u8)(c + 2));
    u8 over = 0;
    if (t && u)
        u = (((u8)(shadow_OAM[c].y - 1) & 7) && t < (u8 *)0xFFD3) ? t + 2 : 0;
    if (t) over = pack_over(t, d);
    if (u) over |= pack_over(u, d);
    return over;
}

static void pack_add(u8 end) {
    u8 c, n, i, first = 0xFF;
    c = oc_pack_s;
    if (c < OAM_CAP_PROTECTED || c >= end) c = OAM_CAP_PROTECTED;
    for (n = (u8)((u8)(end - OAM_CAP_PROTECTED) >> 2); n; --n) {
        if (pack_put(c, 2)) {
            pack_put(c, 0xFE);                        // off again: hidden
            for (i = c; i < (u8)(c + 4); ++i) {
                if (!pack_band(i)) continue;
                oam_cap_hid_y[i] = shadow_OAM[i].y;
                shadow_OAM[i].y = 0;
                ++oam_cap_hidden;
            }
            if (first == 0xFF) first = c;
        }
        c += 4;
        if (c >= end) c = OAM_CAP_PROTECTED;
    }
    if (first != 0xFF) oc_pack_s = first;
}

// --- The boss bar beside a large boss row (#1229, #1241)
// The bar (four cells at y 18, before oam_cap_gen_lo) can share screen
// lines 2-9 with the hero and one 6-wide row of a large body: the Cinder
// Rex (#1229), a 6x4 / 4x6 large boss such as the stage-8 Colossus
// (#1241), or a late miniboss's 4-wide ring row and its wind-up markers
// (#1452). That is 12 OBJs, and the hardware dropped the same two cells
// every frame. The hero and the body stay solid. After the generic cells
// are back, bar_turn counts the bar's eight lines exactly (the band pairs
// over-count stacked body rows) and
// hides only the excess, round robin in the order 0, 2, 1, 3: two over hides
// cells 0 and 2, then 1 and 3, so each cell shows every other build and the
// bar as a whole never goes. A fight with no large body leaves the bar alone.
// The turn steps only on a build that hides: a build counter aliased with
// the Rex row leaving the line every other build, and every build that hid
// hid the same two cells. (A short Rex pass can end two builds in a frame,
// so the screen skips one now and then and shows one set twice; each cell
// still shows about half the time.) The turn lives in free HRAM (WRAM is at
// its stack floor); the line counts reuse the band counters, done with by
// then.
#define oc_bar_s (*(u8 *)0xFF9D)
static const u8 bar_order[4] = { 0, 2, 1, 3 };

static void bar_turn(void) {
    u8 *st = (u8 *)0xFFC1;                              // 15 of the bands
    u8 *o;
    u8 i, k, y, b, run, worst;
    b = boss_bar_oam;
    // boss_bar_oam keeps its last value when the bar goes off (#1452: since
    // the gate admits a late miniboss, not before the bar shows or after the
    // kill), so the bar's own flag first.
    if (!boss_bar_on || b > 36) return;                 // 0xFF: not drawn
    y = shadow_OAM[b].y;
    if (y != BOSS_BAR_OAM_Y) return;
    // The bands still hold this build's charges, and they only over-count:
    // when neither pair around the bar's band is over, no line there is.
    // Most crowded builds in a large-boss arena are crowded elsewhere (#1241:
    // the stage-4 arena's frame time).
    o = (u8 *)(0xFFC1 + ((u8)(BOSS_BAR_OAM_Y - 1) >> 3));
    if ((u8)(o[-1] + o[0]) <= OAM_CAP_PER_LINE && (u8)(o[0] + o[1]) <= OAM_CAP_PER_LINE)
        return;
    for (i = 0; i < 15; ++i) st[i] = 0;
    // st[d]: OBJs whose top is y - 7 + d; line y + k sees d in [k, k + 7].
    y = (u8)(y - 7);
    o = (u8 *)shadow_OAM;
    for (i = 40; i; --i, o += 4) {
        k = (u8)(*o - y);
        if (k < 15) ++st[k];
    }
    run = 0;
    for (k = 0; k < 8; ++k) run += st[k];
    worst = run;
    for (k = 1; k < 8; ++k) {
        run = (u8)(run + st[k + 7] - st[k - 1]);
        if (run > worst) worst = run;
    }
    if (worst <= OAM_CAP_PER_LINE) return;
    worst = (u8)(worst - OAM_CAP_PER_LINE);
    if (worst > 4) worst = 4;
    run = oc_bar_s;
    oc_bar_s = (u8)(run + worst);
    for (k = 0; k < worst; ++k) {
        i = (u8)(b + bar_order[(u8)(run + k) & 3]);
        oam_cap_hid_y[i] = shadow_OAM[i].y;
        shadow_OAM[i].y = 0;
        ++oam_cap_hidden;
    }
}

void oam_cap_apply(void) BANKED {
    u8 lo, hi, h0, h1, a0, a1, blo, bhi, w, pe;
    if (oam_cap_lines_off) return;
    if (LCDC_REG & LCDCF_OBJ16) return;                 // 8x8 bands only
    lines_scan();
    if (!oc_over) return;
    if (large_boss_index != 255) {                      // 6x4 or 4x6
        lo = large_boss_oam_base;
        if (lo >= OAM_CAP_PROTECTED && lo <= 16)
            grid(lo, large_boss_oam_rows == 4 ? 6 : 4, large_boss_oam_rows);
    }
    // The other heroes' Will MAX arts ride the vortex's dispatch and set
    // picsean_vortex_ticks for the whole art, but their cels own only
    // will_maxfx_oam_lo..35 (#1183, #1681). The vortex arms own arms_lo()..35.
    // #1175: the art is a hole in the generic cells, not their ceiling: the
    // generic pass still draws 36 and up, and the art's own cells are
    // cosmetic. Clamping to it kept both (11-16 OBJs on a line in the
    // stage 1-4 boss and sanctuary QA sweep).
    a0 = a1 = 0;
    if (picsean_vortex_ticks) { a0 = arms_lo(); a1 = PICSEAN_VORTEX_OAM_HI; }
    // A 4x4 or 3x3 Colossus body is kept, but arms drawn over its tail or
    // head are arms: only [blo, bhi) is still body. Its grid charge covers
    // the full rows from an intact head; a partial row stays charged cell
    // by cell (over-counted, never under).
    blo = oam_cap_boss_lo; bhi = oam_cap_boss_hi;
    if (!bhi) blo = 0;
    if (bhi && a0 < a1 && will_maxfx_live && !maxfx_on_top()) {
        // A hero's Will MAX art (#1183) owns 32..35 only where no Colossus
        // body is drawn: when the generic pass draws the body over those
        // cells, the body keeps them and the art is the rest of its range.
        // Trimming the body instead hid its bottom row (a Corvin Will MAX
        // in the stage-6 Colossus fight, #1268's curve). When the art was
        // drawn last (room_draw_overlays, after the entity pass), those
        // cells are the art's and the body ends at a0, below (#1357).
        if (a0 < bhi && a1 > blo) {
            if (a0 < blo) a1 = blo; else a0 = bhi;
            if (a0 >= a1) a0 = a1 = 0;
        }
    } else if (bhi && a0 < a1) {
        if (a0 > blo && a0 < bhi) bhi = a0;
        else if (a0 <= blo && a1 > blo) blo = a1 < bhi ? a1 : bhi;
    }
    hi = (u8)(oam_cap_boss_hi - oam_cap_boss_lo);
    // 16: a 4x4 body; 20: the tall 4x5 Duskharrow (#1306); 9: a 3x3 one.
    if (oam_cap_boss_hi && (hi == 16 || hi == 20 || hi == 9) && blo == oam_cap_boss_lo) {
        w = hi == 9 ? 3 : 4;
        hi = (u8)((u8)(bhi - blo) / w);
        if (hi) grid(blo, w, hi);
    }
    lines_pairs();
    if (!oc_over || oam_cap_fits()) return;             // #1883: the real lines
    // The generic cells, below any fixed overlay cell that is live: the
    // reward icon 39, the raft 36..38, the new-monster specialists 35..39.
    lo = oam_cap_gen_lo;
    if (lo < OAM_CAP_PROTECTED) lo = OAM_CAP_PROTECTED;
    w = entity_oam_top;          // the overlay ceiling: 34 under a pendulum
    if (room_major_reward_pending) w = 39;
    if (water_ride_mode && w > WATER_RIDE_OAM) w = WATER_RIDE_OAM;
    if (new_monsters_in_room && w > 35) w = 35;
    hi = entity_oam_high;
    if (hi > w) hi = w;
    if (a1 > w) a1 = w;
    if (a0 < lo) a0 = lo;
    // The generic cells skip exactly the cells the art draws: what precedes
    // the arms (a Serpent body, the boss bar) is below oam_cap_gen_lo or in
    // the Colossus body. A fixed 24 kept the generic FX at 24..31 beside a
    // Serpent, whose arms start at 32.
    h0 = h1 = hi;
    if (picsean_vortex_ticks) {
        h0 = a0;
        h1 = a1;            // the art's range, less any Colossus body cells
        if (h0 > hi) h0 = hi;
        if (h1 > hi) h1 = hi;
        if (h0 < lo) h0 = lo;
        if (h1 < h0) h1 = h0;
    }
    // FX and pickups come off first, so enemies and shots are taken off
    // only from lines that are still over; the art's cells join them.
    oc_low_n = 0;
    low_range(lo, h0);
    hole_take(a0, a1, blo, bhi);
    low_range(h1, hi);
    // #1202: the Cinder pack's bodies come off too, before the enemies and
    // shots are listed, so a line that is over only by the pack keeps them.
    // The pack draws [4, cinder_oam_end) and the generic pass starts there
    // (entity.c); while the Rex is up its 16..39 are not the pack's.
    pe = (cinder_pack_active && cinder_oam_limit == 40) ? cinder_oam_end : 0;
    if (pe) {
        for (w = OAM_CAP_PROTECTED; w < pe; w += 4) pack_take(w);
        // The hero is two rows of two as well, when its rows are 8 apart.
        if (shadow_OAM[1].y == shadow_OAM[0].y && shadow_OAM[3].y == shadow_OAM[2].y
            && shadow_OAM[2].y == (u8)(shadow_OAM[0].y + 8)) {
            pack_take(0);
            pack_put(0, 2);
        }
    }
    // A pair at HRAM offset k is bands k - 1 and k, so the OBJs charged to
    // bands k0 - 1 .. k1 are on a pair that is over. oc_yr bounds y - 1 to
    // those bands, and below 159 (off screen).
    oc_yr[0] = oc_k0 ? (u8)((u8)(oc_k0 - 1) << 3) : 0;
    oc_yr[1] = oc_k1 < 19 ? (u8)((u8)(oc_k1 + 1) << 3) : 159;
    oc_mid_n = 0xD6;                // mid_take's HRAM write cursor
    if (lo < hi) {
        // Around the Colossus body, which is kept.
        u8 b0 = hi, b1 = hi;
        if (bhi > blo) { b0 = blo; b1 = bhi; }
        if (b0 < lo) b0 = lo;
        if (b0 > hi) b0 = hi;
        if (b1 < b0) b1 = b0;
        if (b1 > hi) b1 = hi;
        mid_range(lo, b0, h0, h1);
        mid_range(b1, hi, h0, h1);
    }
    oc_mid_n = (u8)(oc_mid_n - 0xD6);
    oc_lp = oc_mid; oc_ln = oc_mid_n; lines_take();
    // Add enemies and shots back first and FX and pickups after them, each
    // round robin from where the last build stopped showing, so a crowded
    // line flickers through its OBJs.
    walk(oc_mid, oc_mid_n, &oc_ms);
    if (pe) pack_add(pe);
    walk(oc_low, oc_low_n, &oc_s);
    // A large body beside the bar: the Rex, the large boss grid kept above,
    // or a late miniboss's 32x32 ring (#1452: drawn after the generic cells,
    // it is never hidden; stage 8 room 173 put its top row and a wind-up
    // marker on the bar's lines with the hero, 11 OBJs).
    if ((cinder_pack_active && cinder_oam_limit == CINDER_REX_OAM_BASE)
        || (large_boss_index != 255 && large_boss_oam_base >= OAM_CAP_PROTECTED
            && large_boss_oam_base <= 16)
        || late_mb_live)
        bar_turn();
}

#pragma bank 40
// At most 10 OBJs on a scanline that crosses the Colossus body (#1028),
// and on every other line by hiding FX and pickups (#1038, below).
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
#include "game/loop.h"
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
        // x == 0: a later draw parked the slot (move_sprite(i, 0, 0)), so
        // it holds nothing to put back (a hit-stop draw between builds).
        if (!*o && o[1]) *o = y;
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

static void cap_boss(void) {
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

// --- Every other line (#1038) ------------------------------------------
//
// Away from a boss body the crowding is effects: an Ember Depths fight put
// 18 impact sparks on one line (21 OBJs), so the hardware dropped half the
// line, bodies and shots included. The draw scan tags plain FX and 8x8
// pickups with OAM_CAP_LOW and sets oam_cap_tagged; a build with neither
// skips all this.
//
// Counting is by 8-line bands of OAM y: an OBJ is charged once, to band
// (y - 1) >> 3, and covers that band and the next. So a line in band j holds
// at most top[j - 1] + top[j] OBJs, and keeping every such pair <= 10 keeps
// every line <= 10. The counters live in free HRAM (a zero guard band each
// side), where a charge is three one-byte instructions.
//
// lines_scan charges every on-screen OBJ, clears each tag and lists the
// tagged slots. Only when a pair passes 10 does lines_walk take the listed
// OBJs off again and add them back round robin, starting after the last one
// shown; one whose pairs have no room is hidden (y = 0, put back by
// oam_cap_restore). Untagged OBJs (the hero, bodies, shots, residents, boss
// art) are never hidden.
//
// The pass is cosmetic, so it never costs a frame: it runs only while this
// loop pass, with it, still fits in one frame of time (154 lines from the LY
// it began at, less OC_TAIL for what follows the draw). The scan is ~4 lines
// of double-speed time, the walk up to ~13. A pass with no room skips it
// and the hardware drops that frame's extra OBJs as it always did.
#define OC_TAIL      12         // lines after the draw: guard, audio, loop
#define OC_SCAN      6
#define OC_WALK      14

// Lines since this loop pass began. VBlank (LY 144) bumps g_vbl_epoch, so
// count positions from there: p = (LY + 10) mod 154.
static u8 oc_elapsed(void) {
    u8 now = LY_REG, crossed = (u8)(g_vbl_epoch - loop_pass_vbl);
    u8 p0 = loop_pass_ly, p1 = now;
    p0 = (u8)(p0 >= 144 ? p0 - 144 : p0 + 10);
    p1 = (u8)(p1 >= 144 ? p1 - 144 : p1 + 10);
    if (crossed > 1) return 255;
    if (crossed) return (u8)(154 - p0 + p1);
    return p1 >= p0 ? (u8)(p1 - p0) : 255;
}

static u8 oc_late(u8 cost) {
    u8 e = oc_elapsed();
    return (u8)(e == 255 || e > (u8)(154 - OC_TAIL - cost));
}

u8 oam_cap_lines_off;
u8 oam_cap_tagged;          // the draw scan set OAM_CAP_LOW since the last pass
u8 oam_cap_late;            // builds that skipped the pass for time (wraps)
static u8 oc_low[40];       // tagged slots, as shadow_OAM offsets (slot * 4)
static u8 oc_low_n, oc_s, oc_over, oc_off, oc_y;

// HRAM 0xFFC0..0xFFD5: guard, bands 0..19, guard. 0xFF9E..0xFFBF is
// oam_guard's state and DMA routine; nothing else uses HRAM above 0xFF92.
static void lines_scan(void) __naked {
    __asm
    xor a, a
    ld  c, #0xC0
    .rept 22
    ldh (c), a
    inc c
    .endm
    ld  d, a                        ; d: a band reached 6 (a pair may pass 10)
    ld  hl, #_oc_low
    oc_i = 0
    .rept 40
    ld  a, (_shadow_OAM + oc_i * 4)
    dec a
    cp  a, #159
    jr  nc, . + 33                  ; y 0 or >= 160: off screen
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
    ld  a, (_shadow_OAM + oc_i * 4 + 3)
    bit 4, a
    jr  z, . + 10                   ; untagged
    res 4, a
    ld  (_shadow_OAM + oc_i * 4 + 3), a
    ld  (hl), #oc_i * 4             ; list the slot
    inc hl
    oc_i = oc_i + 1
    .endm
    ld  a, l
    sub a, #<_oc_low
    ld  (_oc_low_n), a
    ld  a, d
    ld  (_oc_over), a
    ret
    __endasm;
}

// oc_over = 1 if some pair of neighbouring bands holds more than 10.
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
00051$:
    ld  (_oc_over), a               ; nonzero only on a pair over 10
    ret
    __endasm;
}

// hl = OAM y -> hl = its band in HRAM; oc_y = y. Uses a.
static void band_hl(void) __naked {
    __asm
    ld  a, (hl)
    ld  (_oc_y), a
    dec a
    rrca
    rrca
    rrca
    and a, #31
    add a, #0xC1
    ld  l, a
    ld  h, #0xFF
    ret
    __endasm;
}

static void lines_walk(void) __naked {
    __asm
    ld  a, (_oc_low_n)              ; take the listed OBJs off again
    ld  b, a
    ld  de, #_oc_low
00060$:
    ld  a, (de)
    inc de
    ld  l, a
    ld  h, #>_shadow_OAM
    call _band_hl
    dec (hl)
    dec b
    jr  nz, 00060$
    ld  a, (_oc_low_n)              ; add them back: b left, d = n, e = index
    ld  b, a
    ld  d, a
    ld  a, (_oc_s)
    ld  e, a
00061$:
    ld  a, #<_oc_low
    add a, e
    ld  l, a
    ld  a, #>_oc_low
    adc a, #0
    ld  h, a
    ld  a, (hl)
    ld  (_oc_off), a
    ld  l, a
    ld  h, #>_shadow_OAM
    call _band_hl
    dec l
    ld  a, (hl)
    inc l
    add a, (hl)
    cp  a, #10
    jr  nc, 00064$                  ; the pair above has no room
    ld  a, (hl)
    inc l
    add a, (hl)
    cp  a, #10
    jr  nc, 00064$                  ; the pair below has no room
    dec l
    inc (hl)                        ; shown
    jr  00066$
00064$:
    ld  a, (_oc_off)                ; hidden this build
    ld  l, a
    ld  h, #>_shadow_OAM
    ld  (hl), #0
    srl a
    srl a
    add a, #<_oam_cap_hid_y
    ld  l, a
    ld  a, #>_oam_cap_hid_y
    adc a, #0
    ld  h, a
    ld  a, (_oc_y)
    ld  (hl), a                     ; oam_cap_hid_y[slot] = y
    ld  hl, #_oam_cap_hidden
    inc (hl)
00066$:
    inc e
    ld  a, e
    cp  a, d
    jr  nz, 00065$
    ld  e, #0
00065$:
    dec b
    jr  nz, 00061$
    ret
    __endasm;
}

void oam_cap_apply(void) BANKED {
    u8 i;
    cap_boss();
    if (!oam_cap_tagged || oam_cap_lines_off) return;   // no FX or pickups
    if (LCDC_REG & LCDCF_OBJ16) return;                 // 8x8 bands only
    if (oc_late(OC_SCAN)) { oam_cap_late++; return; }
    oam_cap_tagged = 0;
    lines_scan();
    if (!oc_low_n || !oc_over) return;
    lines_pairs();
    if (!oc_over) return;
    if (oc_late(OC_WALK)) { oam_cap_late++; return; }
    // Round robin: start where the last build stopped showing, so the OBJs
    // hidden then are offered first now.
    while (oc_s >= oc_low_n) oc_s = (u8)(oc_s - oc_low_n);
    i = oam_cap_hidden;
    lines_walk();
    i = (u8)(oc_low_n - (u8)(oam_cap_hidden - i));   // shown this build
    oc_s = (u8)(oc_s + i);
}

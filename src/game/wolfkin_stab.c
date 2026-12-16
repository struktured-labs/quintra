#pragma bank 43
// #1166: Wolfkin's long stab, one segment's frame. Split from
// wolfkin_sword.c (bank 28 has no room), same writes in the same order.
#include <gb/gb.h>
#include <stddef.h>

#include "core/types.h"
#include "game/entity.h"
#include "game/player.h"
#include "game/projectile.h"
#include "game/wolfkin_sword.h"
#include "game/wolfkin_max.h"


/* #1166: the stab's per-frame update, table driven. Every stab segment of
 * every swing ran the generic path: the slash and spin tests, spin_step
 * twice for a blank flag the stab never reads, body_edge_x/y, along() and
 * the blade_tile chain, ~5k clocks a segment a frame in the stage-4 arena.
 * Same writes, same order: age, x/y/vx/vy (place_seg's stab branch), the
 * tile touch, the tile and flip (stab_tile/blade_tile), the Sword Dive leg.
 * Indexed by dir8 (N, NE, E, SE, S, SW, W, NW). */
static const i8 stab_ex[8] = { 4, 16, 16, 16, 4, -8, -8, -8 };   /* body_edge_x */
static const i8 stab_ey[8] = { -8, -8, 4, 16, 16, 16, 4, -8 };   /* body_edge_y */
static const u8 stab_base[8] = {   /* (u8): SDCC 4.5.1 warns 158 on >= 128 */
    (u8)SPR_CLAW_V, (u8)SPR_CLAW_DIAG, (u8)SPR_CLAW_H, (u8)SPR_CLAW_DIAG,
    (u8)SPR_CLAW_V, (u8)SPR_CLAW_DIAG, (u8)SPR_CLAW_H, (u8)SPR_CLAW_DIAG };
static const u8 stab_flip[8] = {
    0, 0, 0, PROJ_VIS_FLIP_Y,
    PROJ_VIS_FLIP_Y, PROJ_VIS_FLIP_X | PROJ_VIS_FLIP_Y, PROJ_VIS_FLIP_X, PROJ_VIS_FLIP_X };

static void stab_place(entity_t *e, u8 touch) {
    u8 dir = (u8)(e->ai_data[7] & 7);
    u8 maxb = (u8)(e->ai_data[7] & SWORD_MAX_BLADE);
    u8 age = e->ai_data[0];
    u8 seg = e->state;
    u8 n, off, last;
    i8 dx = dir8_dx[dir], dy = dir8_dy[dir];
    i16 x, y;
    if (age < 0xF0) e->ai_data[0] = ++age;
    n = seg;
    if (age < n) n = age;               /* thrust grows out from the hand */
    off = (u8)(n << 3);
    if (dir & 1) off = (u8)(off - (u8)(n << 1));    /* DIAG_STEP 6 */
    x = (i16)(player.x + stab_ex[dir]);
    y = (i16)(player.y + stab_ey[dir]);
    if (dx > 0) x = (i16)(x + off); else if (dx < 0) x = (i16)(x - off);
    if (dy > 0) y = (i16)(y + off); else if (dy < 0) y = (i16)(y - off);
    e->x = (ppos_t)x;
    e->y = (ppos_t)y;
    e->vx = 0;
    e->vy = 0;
    if (touch) sword_touch_tiles(e, dir);
    last = (u8)((dir & 1) ? WOLFKIN_DIAG_SEGS - 1 : WOLFKIN_STAB_SEGS - 1);
    if (age < last && seg >= age) {
        if (seg > age) {
            e->sprite_tile = (u8)SPR_CLAW_BLANK;
            e->ai_data[4] = 0;
            goto leg;
        }
        seg = last;
    }
    e->sprite_tile = (u8)(stab_base[dir] + seg);
    e->ai_data[4] = stab_flip[dir];
leg:
    /* Sword Dive: hits knock along the leg (away, then home). */
    if (maxb) {
        e->vx = wolfkin_max_leg_dx;
        e->vy = wolfkin_max_leg_dy;
    }
}

/* stab_place(e, 0) for a segment of the recorded blade, which is never a
 * Sword Dive blade: the same writes in SM83 (age, x, y, vx = vy = 0, tile,
 * flip). sdcccall(1): e in de. */
typedef char stab_seg_layout[(offsetof(entity_t, x) == 3
    && offsetof(entity_t, y) == 7 && offsetof(entity_t, vx) == 10
    && offsetof(entity_t, sprite_tile) == 12 && offsetof(entity_t, state) == 15
    && offsetof(entity_t, ai_data) == 17 && offsetof(player_state_t, x) == 9
    && offsetof(player_state_t, y) == 11 && WOLFKIN_STAB_SEGS == 4
    && WOLFKIN_DIAG_SEGS == 3) ? 1 : -1];

static void stab_seg_fast(entity_t *e) __naked {
    (void)e;
    __asm
    push de                 ; (sp) = e
    ld  hl, #17
    add hl, de
    ld  a, (hl)             ; age
    cp  a, #0xF0
    jr  nc, 00201$
    inc a
    ld  (hl), a
00201$:
    ld  b, a                ; b = age
    ld  hl, #15
    add hl, de
    ld  c, (hl)             ; c = seg
    ld  hl, #24
    add hl, de
    ld  a, (hl)
    and a, #7
    ld  e, a                ; e = dir
    ld  a, c                ; n = min(seg, age)
    cp  a, b
    jr  c, 00202$
    ld  a, b
00202$:
    add a, a                ; 2n
    bit 0, e
    jr  z, 00203$
    ld  d, a                ; diagonal: 6n
    add a, a
    add a, d
    jr  00204$
00203$:
    add a, a                ; cardinal: 8n
    add a, a
00204$:
    ld  d, a                ; d = off
    push bc
    ; x = player.x + stab_ex[dir], then +off (dir 1..3) or -off (5..7)
    ld  hl, #_stab_ex
    ld  a, l
    add a, e
    ld  l, a
    adc a, h
    sub a, l
    ld  h, a
    ld  a, (hl)
    ld  c, a
    rlca
    sbc a, a
    ld  b, a
    ld  hl, #(_player + 9)
    ld  a, (hl+)
    add a, c
    ld  c, a
    ld  a, (hl)
    adc a, b
    ld  b, a
    ld  a, e
    dec a
    cp  a, #3
    jr  nc, 00205$
    ld  a, c
    add a, d
    ld  c, a
    jr  nc, 00206$
    inc b
    jr  00206$
00205$:
    ld  a, e
    sub a, #5
    cp  a, #3
    jr  nc, 00206$
    ld  a, c
    sub a, d
    ld  c, a
    jr  nc, 00206$
    dec b
00206$:
    ldhl sp, #2
    ld  a, (hl+)
    ld  h, (hl)
    ld  l, a
    inc hl
    inc hl
    inc hl
    ld  a, c
    ld  (hl+), a
    ld  (hl), b             ; e->x
    ; y = player.y + stab_ey[dir], then +off (dir 3..5) or -off (7, 0, 1)
    ld  hl, #_stab_ey
    ld  a, l
    add a, e
    ld  l, a
    adc a, h
    sub a, l
    ld  h, a
    ld  a, (hl)
    ld  c, a
    rlca
    sbc a, a
    ld  b, a
    ld  hl, #(_player + 11)
    ld  a, (hl+)
    add a, c
    ld  c, a
    ld  a, (hl)
    adc a, b
    ld  b, a
    ld  a, e
    sub a, #3
    cp  a, #3
    jr  nc, 00207$
    ld  a, c
    add a, d
    ld  c, a
    jr  nc, 00208$
    inc b
    jr  00208$
00207$:
    ld  a, e
    inc a
    and a, #7
    cp  a, #3
    jr  nc, 00208$
    ld  a, c
    sub a, d
    ld  c, a
    jr  nc, 00208$
    dec b
00208$:
    ldhl sp, #2
    ld  a, (hl+)
    ld  h, (hl)
    ld  l, a
    ld  a, #7
    add a, l
    ld  l, a
    adc a, h
    sub a, l
    ld  h, a
    ld  a, c
    ld  (hl+), a
    ld  (hl), b             ; e->y (+7)
    inc hl                  ; +9 y_pad
    inc hl                  ; +10 vx
    xor a, a
    ld  (hl+), a
    ld  (hl), a             ; vx = vy = 0
    pop bc                  ; b = age, c = seg
    ; last = diagonal ? 2 : 3; if (age < last && seg >= age) ...
    ld  a, e
    and a, #1
    ld  a, #3
    jr  z, 00209$
    dec a
00209$:
    cp  a, b
    jr  c, 00211$           ; last < age
    jr  z, 00211$           ; last == age
    ld  h, a                ; h = last
    ld  a, c
    cp  a, b
    jr  c, 00211$           ; seg < age
    jr  z, 00210$           ; seg == age: the tip tile
    pop hl                  ; seg > age: not grown out yet
    ld  de, #12
    add hl, de
    ld  (hl), #(SPR_SWORD_BASE + 13)
    ld  de, #9
    add hl, de
    ld  (hl), #0            ; ai_data[4] = 0
    ret
00210$:
    ld  c, h                ; seg = last
00211$:
    ld  hl, #_stab_base
    ld  a, l
    add a, e
    ld  l, a
    adc a, h
    sub a, l
    ld  h, a
    ld  a, (hl)
    add a, c
    ld  c, a                ; c = tile
    ld  hl, #_stab_flip
    ld  a, l
    add a, e
    ld  l, a
    adc a, h
    sub a, l
    ld  h, a
    ld  b, (hl)             ; b = flip
    pop hl
    ld  de, #12
    add hl, de
    ld  (hl), c
    ld  de, #9
    add hl, de
    ld  (hl), b
    ret
    __endasm;
}

/* The leader's work in SM83 (sdcccall(1): idx in a): wolfkin_stab_live =
 * the recorded slots from idx up that are idx itself or active, a
 * projectile of this blade (FANG aux, ai_data[7] == key) with time left,
 * in slot order; each placed with stab_seg_fast; wolfkin_stab_box = the
 * box covering them (signed: x0, y0 inclusive, x1, y1 exclusive). */
typedef char stab_lead_layout[(offsetof(entity_t, type) == 0
    && offsetof(entity_t, flags) == 1 && offsetof(entity_t, state_timer) == 16
    && offsetof(entity_t, hitbox) == 25 && sizeof(entity_t) == 28
    && ENT_PROJECTILE == 1 && EF_ACTIVE == 0x01
    && PROJ_AUX_WOLFKIN_FANG < 256) ? 1 : -1];

static u8 sl_idx, sl_k;

/* hl = &entities[a] (a < 32), keeps bc. */
static void ent_at(void) __naked {
    __asm
    ld  l, a
    ld  h, #0
    add hl, hl
    add hl, hl              ; 4i
    ld  d, h
    ld  e, l
    add hl, hl
    add hl, hl
    add hl, hl              ; 32i
    ld  a, l
    sub a, e
    ld  l, a
    ld  a, h
    sbc a, d
    ld  h, a                ; 28i
    ld  de, #_entities
    add hl, de
    ret
    __endasm;
}

/* Signed i16 at hl against bc (high bytes compared with the sign flipped,
 * so the unsigned borrow is the signed order). smin: *hl = bc if bc < *hl.
 * smax: *hl = bc if bc > *hl. Both keep hl and bc. */
static void smin(void) __naked {
    __asm
    inc hl
    ld  a, (hl)
    xor a, #0x80
    ld  d, a                        ; v.hi ^ 0x80
    ld  a, b
    xor a, #0x80
    ld  e, a                        ; c.hi ^ 0x80
    dec hl
    ld  a, c
    sub a, (hl)
    ld  a, e
    sbc a, d                        ; carry: bc < v
    ret nc
    ld  (hl), c
    inc hl
    ld  (hl), b
    dec hl
    ret
    __endasm;
}

static void smax(void) __naked {
    __asm
    inc hl
    ld  a, (hl)
    xor a, #0x80
    ld  d, a
    ld  a, b
    xor a, #0x80
    ld  e, a
    dec hl
    ld  a, (hl)
    sub a, c
    ld  a, d
    sbc a, e                        ; carry: v < bc
    ret nc
    ld  (hl), c
    inc hl
    ld  (hl), b
    dec hl
    ret
    __endasm;
}

/* Grow wolfkin_stab_box by the box of the entity at hl. */
static void box_add(void) __naked {
    __asm
    push hl
    inc hl
    inc hl
    inc hl
    ld  a, (hl+)
    ld  c, a
    ld  b, (hl)                     ; bc = x
    ld  hl, #_wolfkin_stab_box
    call _smin
    pop hl
    push hl
    ld  de, #25
    add hl, de
    ld  a, (hl)                     ; hitbox
    swap a
    and a, #0x0F                    ; w
    add a, c
    ld  c, a
    jr  nc, 00330$
    inc b
00330$:                             ; bc = x + w
    ld  hl, #(_wolfkin_stab_box + 4)
    call _smax
    pop hl
    push hl
    ld  de, #7
    add hl, de
    ld  a, (hl+)
    ld  c, a
    ld  b, (hl)                     ; bc = y
    ld  hl, #(_wolfkin_stab_box + 2)
    call _smin
    pop hl
    ld  de, #25
    add hl, de
    ld  a, (hl)
    and a, #0x0F                    ; h
    add a, c
    ld  c, a
    jr  nc, 00331$
    inc b
00331$:                             ; bc = y + h
    ld  hl, #(_wolfkin_stab_box + 6)
    jp  _smax
    __endasm;
}

static void stab_lead(u8 idx) __naked {
    (void)idx;
    __asm
    ld  (_sl_idx), a
    xor a, a
    ld  (_wolfkin_stab_live_n), a
    ld  (_sl_k), a
00301$:                             ; for each recorded slot
    ld  a, (_sl_k)
    ld  hl, #_wolfkin_stab_n
    cp  a, (hl)
    jr  nc, 00310$
    ld  hl, #_wolfkin_stab_slot
    add a, l
    ld  l, a
    adc a, h
    sub a, l
    ld  h, a
    ld  a, (hl)                     ; s
    ld  c, a
    ld  a, (_sl_idx)
    ld  b, a
    ld  a, c
    cp  a, b
    jr  c, 00309$                   ; s < idx: passed this pass
    jr  z, 00305$                   ; the caller: live
    call _ent_at                    ; hl = &entities[s] (keeps c)
    ld  a, (hl+)                    ; type
    dec a                           ; ENT_PROJECTILE
    jr  nz, 00309$
    bit 0, (hl)                     ; flags & EF_ACTIVE
    jr  z, 00309$
    ld  de, #15
    add hl, de                      ; +16 state_timer
    ld  a, (hl)
    or  a, a
    jr  z, 00309$
    ld  de, #7
    add hl, de                      ; +23 ai_data[6]
    ld  a, (hl+)
    cp  a, #PROJ_AUX_WOLFKIN_FANG
    jr  nz, 00309$
    ld  a, (_wolfkin_stab_key)
    cp  a, (hl)                     ; +24 ai_data[7]
    jr  nz, 00309$
00305$:                             ; insert c into live, slot order
    ld  a, (_wolfkin_stab_live_n)
    ld  b, a                        ; b = j = n
    inc a
    ld  (_wolfkin_stab_live_n), a
    ld  hl, #_wolfkin_stab_live
    ld  a, l
    add a, b
    ld  l, a
    adc a, h
    sub a, l
    ld  h, a                        ; hl = &live[j]
00306$:
    ld  a, b
    or  a, a
    jr  z, 00308$
    dec hl
    ld  a, (hl+)                    ; live[j - 1]
    cp  a, c
    jr  c, 00308$                   ; live[j - 1] < s: stop
    jr  z, 00308$
    ld  (hl-), a                    ; live[j] = live[j - 1]
    dec b
    jr  00306$
00308$:
    ld  (hl), c
00309$:
    ld  hl, #_sl_k
    inc (hl)
    jr  00301$
00310$:                             ; place each, slot order
    ld  hl, #_wolfkin_stab_box      ; x0 = y0 = 0x7FFF, x1 = y1 = 0x8000
    ld  a, #0xFF
    ld  (hl+), a
    ld  a, #0x7F
    ld  (hl+), a
    ld  a, #0xFF
    ld  (hl+), a
    ld  a, #0x7F
    ld  (hl+), a
    xor a, a
    ld  (hl+), a
    ld  a, #0x80
    ld  (hl+), a
    xor a, a
    ld  (hl+), a
    ld  a, #0x80
    ld  (hl), a
    xor a, a
    ld  (_sl_k), a
00311$:
    ld  a, (_sl_k)
    ld  hl, #_wolfkin_stab_live_n
    cp  a, (hl)
    jr  nc, 00320$
    ld  hl, #_wolfkin_stab_live
    add a, l
    ld  l, a
    adc a, h
    sub a, l
    ld  h, a
    ld  a, (hl)
    call _ent_at
    push hl
    ld  d, h
    ld  e, l
    call _stab_seg_fast
    pop hl
    call _box_add
    ld  hl, #_sl_k
    inc (hl)
    jr  00311$
00320$:
    ret
    __endasm;
}

/* #1166: one update for the whole long stab. Segments update in slot
 * order (entity_update_from), each after its own timer tick, which kills a
 * segment whose timer is spent instead of updating it. The first of the
 * blade's recorded segments to arrive in a pass (entity_update_pass) is the
 * lowest live one. It places every live segment, in slot order as before:
 * itself and each later one still active, of this blade (its key) and
 * with time left, so not killed at its own tick. Then it touches the
 * blade's tiles once (sword_touch_stab) and leaves the live list for
 * combat. A later segment on that list finds its frame done. Any other
 * segment (a Sword Dive blade, one left from an earlier swing, or a slot
 * not given) keeps the per-segment update. */

void wolfkin_stab_update(entity_t *e, u8 idx) BANKED {
    u8 k;
    if (wolfkin_stab_n && idx != 0xFF && e->ai_data[7] == wolfkin_stab_key) {
        if (wolfkin_stab_pass == entity_update_pass) {
            for (k = 0; k < wolfkin_stab_live_n; ++k)
                if (wolfkin_stab_live[k] == idx) return;
        } else {
            for (k = 0; k < wolfkin_stab_n; ++k)
                if (wolfkin_stab_slot[k] == idx) goto lead;
        }
    }
    stab_place(e, 1);
    return;
lead:
    stab_lead(idx);   /* places the blade; live list and covering box */
    wolfkin_stab_pass = entity_update_pass;
    sword_touch_stab();
}

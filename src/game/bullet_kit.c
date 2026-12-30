#pragma bank 24   /* pinned: see bullet_kit.h for the kit's banks */
// The bullet kit (#1766): one bullet. bullet_move.c flies them.
#include <gb/gb.h>
#include <stddef.h>

#include "game/boss_projectile.h"
#include "game/bullet_kit.h"
#include "game/boss_pace.h"
#include "game/run_state.h"
#include "game/hexa_boss.h"

u8 kit_live;
u8 kit_cap_room;                 // #1910
u8 kit_damage = 1;
static u8 kt_x, kt_y, kt_a, kt_k, kt_speed;   // kit_fill's arguments

static const i8 kit_sine[32] = {
    0,3,6,9,11,13,15,16,16,16,15,13,11,9,6,3,
    0,-3,-6,-9,-11,-13,-15,-16,-16,-16,-15,-13,-11,-9,-6,-3
};

// By style: speed (1/16 px a frame), then five entity bytes: hitbox, life,
// draw shape, tile (OBJ bank 1; the 16x16 pair is the boss atlas, bank 0)
// and palette (| 8 for bank 1).
#define SMALL(speed, tile, pal) { speed, 0x55, 240, BOSS_SHAPE_PELLET, tile, pal }
#define BIG(pal) { 10, 0xEE, 88, BOSS_SHAPE_SEED, 210, pal }
static const u8 kit_style[KIT_STYLES][6] = {
    SMALL(36, 23, 0x0D), SMALL(32, 34, 0x0C), SMALL(24, 36, 0x0B), SMALL(24, 39, 0x08),
    SMALL(20, 32, 0x0F), SMALL(16, 30, 0x0D), BIG(3), BIG(4),
    { 16, 0xEE, 240, BOSS_SHAPE_SEED, 0, 0x0A }        // KIT_PEARL
};
// The two that point: tile offset and flips by eighth of a turn from north
// (0 vertical, 1 horizontal, 2 diagonal).
static const u8 kit_face[8] = {
    0, 2, 1, 2 | S_FLIPY, S_FLIPY, 2 | S_FLIPX | S_FLIPY, 1 | S_FLIPX, 2 | S_FLIPX
};

// Everything a bullet needs but its facing, into the fresh entity e: the
// style's row, the fields every bullet shares and the 8.8 velocity (whole
// part in vx / vy, fraction in the pad bytes). SDCC spent 540 bytes on it.
// ai_data[1] and [3] make it a boss spiral whose turn is taken, which
// entity_update.c's spiral_off_tick skips.
static void kit_fill(entity_t *e) __naked {
    (void)e;
    __asm
        ld  a, (_kt_k)
        ld  c, a
        add a, a
        add a, c
        add a, a                ; six bytes a row
        ld  hl, #_kit_style
        add a, l
        ld  c, a
        adc a, h
        sub a, c
        ld  b, a                ; bc = the row
        ld  hl, #1
        add hl, de
        set 7, (hl)             ; EF_BOSS_PROJECTILE
        ld  a, (bc)
        ld  hl, #_boss_pace     ; #1997: 1 an eighth faster, 2 a quarter
        bit 0, (hl)
        jr  z, 24099$
        ld  h, a
        srl a
        srl a
        srl a
        add a, h
        jr  24100$
    24099$:
        bit 1, (hl)
        jr  z, 24100$
        ld  h, a
        srl a
        srl a
        add a, h
    24100$:
        ld  hl, #_kt_speed
        bit 7, (hl)             ; KIT_PETAL: three quarters
        jr  z, 24101$
        ld  (hl), a
        srl a
        srl a
        cpl
        inc a
        add a, (hl)
    24101$:
        ld  (hl), a
        inc bc
        ld  l, #25              ; hitbox
        call 24120$
        ld  l, #16              ; state_timer
        call 24120$
        ld  l, #21              ; shape
        call 24120$
        ld  l, #12              ; sprite_tile
        call 24120$
        ld  l, #13              ; palette
        call 24120$
        ld  bc, #24140$
    24102$:                     ; {offset, value} pairs shared by all
        ld  a, (bc)
        inc bc
        or  a, a
        jr  z, 24103$
        ld  l, a
        call 24120$
        jr  24102$
    24103$:                     ; {offset, address} pairs
        ld  a, (bc)
        inc bc
        or  a, a
        jr  z, 24104$
        push af
        ld  a, (bc)
        ld  l, a
        inc bc
        ld  a, (bc)
        ld  h, a
        inc bc
        pop af
        push bc
        ld  c, (hl)
        ld  l, a
        ld  h, #0
        add hl, de
        ld  (hl), c
        pop bc
        jr  24103$
    24104$:
        ld  a, (_kt_a)
        call 24130$             ; hl = sine * speed
        ld  b, h
        ld  c, l
        ld  hl, #10
        add hl, de
        ld  (hl), b
        ld  hl, #5
        add hl, de
        ld  (hl), c
        ld  a, (_kt_a)
        add a, #24              ; -cosine
        and a, #31
        call 24130$
        ld  b, h
        ld  c, l
        ld  hl, #11
        add hl, de
        ld  (hl), b
        ld  hl, #9
        add hl, de
        ld  (hl), c
        ret
    24120$:                     ; e[l] = *bc++
        ld  h, #0
        add hl, de
        ld  a, (bc)
        ld  (hl), a
        inc bc
        ret
    24130$:                     ; hl = kit_sine[a] * kt_speed
        ld  hl, #_kit_sine
        add a, l
        ld  l, a
        adc a, h
        sub a, l
        ld  h, a
        ld  b, (hl)
        ld  hl, #0
        ld  a, b
        or  a, a
        ret z
        bit 7, a
        jr  z, 24131$
        cpl
        inc a
    24131$:
        push de
        ld  c, a
        ld  a, (_kt_speed)
        ld  e, a
        ld  d, #0
    24132$:
        add hl, de
        dec c
        jr  nz, 24132$
        pop de
        bit 7, b
        ret z
        xor a, a
        sub a, l
        ld  l, a
        sbc a, a
        sub a, h
        ld  h, a
        ret
    24140$:
        .db 14, 1               ; hp
        .db 18, 3               ; ai_data[1] = BOSS_SHOT_SPIRAL
        .db 20, 1               ; ai_data[3]: age
        .db 23, 0xD1            ; ai_data[6] = KIT_MARKER
        .db 0
        .db 3
        .dw _kt_x
        .db 7
        .dw _kt_y
        .db 15
        .dw _kt_k
        .db 17
        .dw _kt_a
        .db 24
        .dw _entity_anim_counter
        .db 26
        .dw _kit_damage
        .db 0
    __endasm;
}

void kit_shot(u8 x, u8 y, u8 angle, u8 style) BANKED {
    u8 i, p;
    entity_t *e;
    if (!kit_room()) return;
    i = entity_spawn(ENT_PROJECTILE);
    boss_pace = BOSS_PACE();
    kt_speed = style;
    kt_k = style &= 15u;
    kt_a = angle & 31u;
    p = style >= KIT_ORB ? 7u : 3u;
    kt_x = (u8)(x - p);
    kt_y = (u8)(y - p);
    e = &entities[i];
    kit_fill(e);
    if (style == KIT_NEEDLE || style == KIT_SHARD) {
        p = kit_face[((u8)(angle + 2u) >> 2) & 7u];
        e->sprite_tile += p & 3u;
        e->palette |= p & (S_FLIPX | S_FLIPY);
    }
    kit_live++;
}

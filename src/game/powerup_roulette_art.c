#pragma bank 27

/* Roulette capsule FX and four replacement faces.
   GPT Image 2.6 Sunburst, quantized and cleaned to 8x8 2bpp.
   OBJ VRAM bank 1, tiles 192-199 (gap after bomb-wave 188-191,
   before WILL_MAXFX 200-203).
   Tile 0 is a top-left quarter-bezel; the other three corners are
   the same tile with S_FLIPX / S_FLIPY around the 8x8 icon. */
#include <gb/gb.h>
#include "render/tiles.h"

const u8 sprite_roulette_fx[8][16] = {
    { 0x3F, 0x7F, 0x7F, 0xC0, 0x40, 0xC0, 0x40, 0xC0, 0x40, 0xC0, 0x40, 0xC0, 0x40, 0xC0, 0x00, 0x80 }, /* frame_corner */
    { 0x01, 0x01, 0x08, 0x0A, 0x20, 0x04, 0x40, 0x50, 0x82, 0x12, 0x04, 0x10, 0x20, 0x20, 0x00, 0x40 }, /* smear */
    { 0x10, 0x00, 0x08, 0x00, 0x08, 0x24, 0x99, 0x08, 0x7E, 0x18, 0x10, 0x14, 0x08, 0x00, 0x10, 0x00 }, /* spark_a */
    { 0x10, 0x10, 0x11, 0x44, 0x38, 0x10, 0xFE, 0x92, 0x38, 0x10, 0x88, 0x22, 0x10, 0x10, 0x00, 0x00 }, /* spark_b */
    { 0x22, 0x66, 0x66, 0xC3, 0x66, 0x42, 0x66, 0x00, 0x7E, 0x99, 0x66, 0x00, 0x66, 0x00, 0x00, 0x42 }, /* face_formation */
    { 0x3C, 0x18, 0x42, 0x42, 0x81, 0x00, 0x81, 0x81, 0x81, 0x81, 0x81, 0x00, 0x42, 0x42, 0x3C, 0x18 }, /* face_halo */
    { 0x03, 0x06, 0x06, 0x0E, 0x0E, 0x18, 0x18, 0x30, 0x30, 0x60, 0x60, 0xC0, 0x80, 0xC0, 0x00, 0x80 }, /* face_longreach */
    { 0x00, 0x42, 0xC3, 0xA5, 0xE7, 0xA5, 0x66, 0x00, 0x66, 0xC3, 0x42, 0x42, 0x00, 0x00, 0x00, 0x00 }, /* face_wingmates */
};

void tiles_load_roulette_fx(void) BANKED {
    /* Caller must have VBK_REG = 1. */
    set_sprite_data(SPR_ROULETTE_FRAME, 8, sprite_roulette_fx[0]);
}

#include "game/entity.h"
#include "game/pickup.h"
#include "game/powerup.h"


i8 powerup_roulette_bob;
u8 powerup_roulette_fxflags;
u8 powerup_roulette_spark_t;

static u8 roulette_pop;
static u8 roulette_smear_t;
static const i8 roulette_pop_bob[3] = { -2, -3, -1 };


static const u8 face_tile[POWERUP_COUNT] = {
    0, SPR_ITEM_WARD_CHARM, SPR_ITEM_MANA_GEM, SPR_HEART,
    SPR_ROULETTE_FACE_FORM, SPR_ROULETTE_FACE_HALO, SPR_ROULETTE_FACE_REACH,
    SPR_ITEM_BLAST_SEED, SPR_ROULETTE_FACE_WING, SPR_COMPANION_WALK_A
};
static const u8 face_pal[POWERUP_COUNT] = {
    0, 0x01, 0x06, 0x07, 0x02, 0x05, 0x04, 0x04, 0x01, 0x03
};

void powerup_roulette_apply_face(entity_t *e, u8 id, u8 lock) BANKED {
    u8 tile, prop, flash;
    if (id == POWERUP_NONE || id >= POWERUP_COUNT) return;
    e->ai_data[1] = id;
    e->ai_data[2] = id;
    tile = face_tile[id];
    e->sprite_tile = tile;
    flash = (u8)(lock && lock <= 6 && (lock & 1));
    prop = flash ? 0x00 : face_pal[id];
    if (tile >= SPR_ROULETTE_FRAME && tile < SPR_COMPANION_WALK_A) prop |= (u8)S_BANK;
    e->palette = prop;
}

void powerup_roulette_clear_fx(void) BANKED {
    powerup_roulette_bob = 0;
    powerup_roulette_fxflags = 0;
    powerup_roulette_spark_t = 0;
    roulette_pop = 0;
    roulette_smear_t = 0;
}

void powerup_roulette_tick_fx(u8 just_changed, u8 locking, u8 lock_frame) BANKED {
    u8 flags = RF_FRAME;
    powerup_roulette_bob = 0;
    if (just_changed) {
        roulette_pop = 3;
        roulette_smear_t = 2;
    }
    if (locking) {
        // Rise above the 16x16 hero so the winning face stays readable
        // (player OAM 0-3 would otherwise cover the icon on overlap).
        if (lock_frame) {
            if (lock_frame < 4) powerup_roulette_bob = (i8)(-4 * lock_frame);
            else powerup_roulette_bob = -16;
        }
        if (lock_frame && lock_frame <= 16) flags |= RF_SPARK;
        if (lock_frame && lock_frame <= 3) {
            flags |= RF_SMEAR;
            roulette_smear_t = 1;
        }
        powerup_roulette_spark_t = lock_frame;
    } else {
        if (roulette_pop) {
            powerup_roulette_bob = roulette_pop_bob[3 - roulette_pop];
            roulette_pop--;
        }
        if (roulette_smear_t) {
            flags |= RF_SMEAR;
            roulette_smear_t--;
        }
    }
    powerup_roulette_fxflags = flags;
}


static const i8 spark_ox[8] = { 8, 6, 0, -6, -8, -6,  0,  6 };
static const i8 spark_oy[8] = { 0,-6,-8, -6,  0,  6,  8,  6 };

static u8 emit(u8 oam, u8 x, u8 y, u8 tile, u8 prop) {
    OAM_item_t *it;
    if (oam >= entity_oam_cap) return oam;
    if (y <= 8 || y >= 152 || x == 0 || x >= 168) return oam;
    it = &shadow_OAM[oam];
    it->y = y;
    it->x = x;
    it->tile = tile;
    it->prop = prop;
    return (u8)(oam + 1);
}

// #1166: the icon bob and the four bezel cells, in SM83. In: dc_oam,
// dc_sx, dc_sy and a = flags & RF_FRAME; out: the same three as the C
// did them (sx/sy read back from the bobbed icon). Each cell is emit()'s
// test and write. The C cost ~3k clocks on every pass a roulette spins
// (the stage-4 arena keeps one up the whole fight).
static u8 dc_oam, dc_sx, dc_sy;
typedef char deco_frame_layout[(S_FLIPX == 0x20 && S_FLIPY == 0x40
    && RF_FRAME == 0x01) ? 1 : -1];
static void deco_frame(u8 frame) __naked {
    (void)frame;
    __asm
    ld  b, a                        ; flags & RF_FRAME
    ld  a, (_dc_oam)
    or  a, a
    jr  z, 00410$                   ; no icon to bob
    dec a
    add a, a
    add a, a
    ld  l, a
    ld  h, #>_shadow_OAM            ; the icon, shadow_OAM[oam - 1]
    ld  a, (_powerup_roulette_bob)
    ld  c, a
    ld  a, (hl)
    add a, c                        ; ny = y + bob
    bit 7, c
    jr  z, 00401$
    jr  nc, 00403$                  ; bob < 0 and ny < 0
    jr  00402$
00401$:
    jr  c, 00403$                   ; bob >= 0 and ny > 255
00402$:
    cp  a, #17
    jr  c, 00403$                   ; ny <= 16
    cp  a, #152
    jr  nc, 00403$                  ; ny >= 152
    ld  (hl), a
00403$:
    ld  a, (hl+)
    ld  (_dc_sy), a
    ld  a, (hl)
    ld  (_dc_sx), a
00410$:
    ld  a, b
    or  a, a
    ret z
    ld  a, (_dc_sy)
    sub a, #4
    ld  d, a                        ; sy - 4
    ld  a, (_dc_sx)
    sub a, #4
    ld  e, a                        ; sx - 4
    ld  c, #SPR_ROULETTE_PROP
    call 00420$
    ld  a, e
    add a, #8
    ld  e, a                        ; sx + 4
    ld  c, #(SPR_ROULETTE_PROP | 0x20)    ; S_FLIPX
    call 00420$
    ld  a, d
    add a, #8
    ld  d, a                        ; sy + 4
    ld  a, e
    sub a, #8
    ld  e, a                        ; sx - 4
    ld  c, #(SPR_ROULETTE_PROP | 0x40)    ; S_FLIPY
    call 00420$
    ld  a, e
    add a, #8
    ld  e, a                        ; sx + 4
    ld  c, #(SPR_ROULETTE_PROP | 0x60)    ; both
00420$:                             ; emit(dc_oam, e, d, FRAME, c)
    ld  a, (_entity_oam_cap)
    ld  b, a
    ld  a, (_dc_oam)
    cp  a, b
    ret nc                          ; oam >= entity_oam_cap
    ld  b, a
    ld  a, d
    cp  a, #9
    ret c                           ; y <= 8
    cp  a, #152
    ret nc                          ; y >= 152
    ld  a, e
    or  a, a
    ret z                           ; x == 0
    cp  a, #168
    ret nc                          ; x >= 168
    ld  a, b
    add a, a
    add a, a
    ld  l, a
    ld  h, #>_shadow_OAM
    ld  a, d
    ld  (hl+), a
    ld  a, e
    ld  (hl+), a
    ld  (hl), #SPR_ROULETTE_FRAME
    inc l
    ld  (hl), c
    ld  a, b
    inc a
    ld  (_dc_oam), a
    ret
    __endasm;
}

u8 powerup_roulette_decorate(u8 oam, u8 sx, u8 sy) BANKED {
    u8 flags = powerup_roulette_fxflags;
    u8 t, i, k, tile, pal;
    if (!flags) return oam;

    /* Apply the bounce to the icon we just wrote (shadow_OAM[oam - 1]),
       then to the FX; the bezel is four FRAME cells round it. */
    dc_oam = oam;
    dc_sx = sx;
    dc_sy = sy;
    deco_frame((u8)(flags & RF_FRAME));
    oam = dc_oam;
    sx = dc_sx;
    sy = dc_sy;
    if (flags & RF_SMEAR)
        oam = emit(oam, sx, sy, SPR_ROULETTE_SMEAR, SPR_ROULETTE_PROP);
    if (flags & RF_SPARK) {
        t = powerup_roulette_spark_t;
        pal = ((t & 2) ? (u8)(S_BANK) : SPR_ROULETTE_PROP);
        for (i = 0; i < 4; ++i) {
            k = (u8)(((t >> 1) + (u8)(i << 1)) & 7);
            tile = (u8)(((t + i) & 1) ? SPR_ROULETTE_SPARK_B
                : SPR_ROULETTE_SPARK_A);
            oam = emit(oam, (u8)(sx + spark_ox[k]), (u8)(sy + spark_oy[k]),
                tile, pal);
        }
    }
    return oam;
}

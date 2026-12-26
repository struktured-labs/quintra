#pragma bank 15
#include <gb/gb.h>
#include <gb/cgb.h>
#include <string.h>
#include "game/enemy_ai.h"
#include "game/room.h"
#include "render/palette.h"
#include "render/tiles.h"
#include "game/briar_crown.h"
#include "game/briar_snake.h"

u8 serpent_body_dirty;
// #1499: in boss_overlay (boss_overlay.h), shared with the other Colossi's tables.
extern u8 serpent_body_cells[68];
extern u8 serpent_body_next[68], serpent_body_changed[68];
#define body_next serpent_body_next
#define body_changed serpent_body_changed
static u8 body_load;
// #1467 Briar Crown: cells holding a live (unwithered) segment, and cells
// briar_crown.c asks to repaint (a bud moved, ripened or a wither changed).
extern u8 serpent_body_live[68];
extern u8 serpent_body_touch[68];
// Act III: live cells drawn as roses. Pollen Storm: floor cells marked.
extern u8 serpent_body_rose[68];
extern u8 serpent_body_pollen[68];
/* #1726: the tail in two states, so a glance says whether it can be crossed.
   body_art is thorn: dark-cored plates with gold barbs, a wall (gold discs are buds). vine_art is the
   young or slack tail: smooth green, walk through it. Order: centre, top,
   bottom, left, right, top-left, top-right, bottom-left, bottom-right edge. */
static const u8 body_art[144] = {
    0x42,0x42,0xff,0x81,0x42,0x3c,0x99,0x66,0x99,0x66,0x42,0x3c,0xff,0x81,0x42,0x42,
    0x92,0x92,0xff,0x00,0x81,0x7e,0x18,0xe7,0x18,0xe7,0x81,0x7e,0xff,0x00,0x49,0x49,
    0x92,0x92,0xff,0x00,0x81,0x7e,0x18,0xe7,0x18,0xe7,0x81,0x7e,0xff,0x00,0x49,0x49,
    0xe6,0x98,0x43,0x3d,0x42,0x3c,0xda,0xa4,0x5b,0x25,0x42,0x3c,0xc2,0xbc,0x67,0x19,
    0xe6,0x98,0x43,0x3d,0x42,0x3c,0xda,0xa4,0x5b,0x25,0x42,0x3c,0xc2,0xbc,0x67,0x19,
    0x42,0x42,0xff,0x81,0x42,0x3c,0x99,0x66,0x99,0x66,0x42,0x3c,0xff,0x81,0x42,0x42,
    0x42,0x42,0xff,0x81,0x42,0x3c,0x99,0x66,0x99,0x66,0x42,0x3c,0xff,0x81,0x42,0x42,
    0x42,0x42,0xff,0x81,0x42,0x3c,0x99,0x66,0x99,0x66,0x42,0x3c,0xff,0x81,0x42,0x42,
    0x42,0x42,0xff,0x81,0x42,0x3c,0x99,0x66,0x99,0x66,0x42,0x3c,0xff,0x81,0x42,0x42,
};
static const u8 vine_art[144] = {
    0x00,0x00,0x3c,0x00,0x42,0x3c,0x91,0x6e,0x81,0x7e,0x42,0x3c,0x3c,0x00,0x00,0x00,
    0x00,0x00,0x7e,0x00,0x81,0x7e,0x22,0xdd,0x00,0xff,0x81,0x7e,0x7e,0x00,0x00,0x00,
    0x00,0x00,0x7e,0x00,0x81,0x7e,0x22,0xdd,0x00,0xff,0x81,0x7e,0x7e,0x00,0x00,0x00,
    0x24,0x18,0x42,0x3c,0x52,0x2c,0x42,0x3c,0x42,0x3c,0x42,0x3c,0x52,0x2c,0x24,0x18,
    0x24,0x18,0x42,0x3c,0x52,0x2c,0x42,0x3c,0x42,0x3c,0x42,0x3c,0x52,0x2c,0x24,0x18,
    0x00,0x00,0x3c,0x00,0x42,0x3c,0x91,0x6e,0x81,0x7e,0x42,0x3c,0x3c,0x00,0x00,0x00,
    0x00,0x00,0x3c,0x00,0x42,0x3c,0x91,0x6e,0x81,0x7e,0x42,0x3c,0x3c,0x00,0x00,0x00,
    0x00,0x00,0x3c,0x00,0x42,0x3c,0x91,0x6e,0x81,0x7e,0x42,0x3c,0x3c,0x00,0x00,0x00,
    0x00,0x00,0x3c,0x00,0x42,0x3c,0x91,0x6e,0x81,0x7e,0x42,0x3c,0x3c,0x00,0x00,0x00,
};
/* Same four colors as Verdant Hollow's boss OBJ palette, so the coil
   and the hood are one creature. */
static const u16 body_palette[4] = {
    0x0000, 0x1902, 0x2EE5, 0x235F
};

void serpent_body_reset(void) BANKED {
    u8 i;
    for (i=0;i<68;++i)
        serpent_body_cells[i]=serpent_body_live[i]=serpent_body_touch[i]
            =serpent_body_rose[i]=serpent_body_pollen[i]=0;
    serpent_body_dirty=body_load=1;
}

// #1726: the marks, one pass from the neck out. x and y are pixels: a row is
// (y >> 3) * 4 bytes, its byte x >> 6, and the bit comes from a table (SDCC
// shifts by a variable one bit at a time).
static const u8 bit_of[8] = { 1, 2, 4, 8, 16, 32, 64, 128 };

static void mark_all(void) {
    u8 n=serpent_tail_visible, seg, x, y, bit, at;
    const u8 *px=serpent_tail_x+1, *py=serpent_tail_y+1;
    if (n>=serpent_tail_count) n=(u8)(serpent_tail_count-1);
    for (seg=1;seg<=n;++seg) {
        x=*px++;
        y=*py++;
        if (x<8 || x>=216 || y<8 || y>=128) continue;
        at=(u8)(((u8)(y>>1)&0xFC)|(u8)(x>>6));
        bit=bit_of[(u8)(x>>3)&7];
        body_next[at]|=bit;
        if (seg>=br_wither || seg<=br_stretch) continue;
        serpent_body_live[at]|=bit;
        if (seg<br_rose) serpent_body_rose[at]|=bit;
    }
}

// Dead-twig variant by cell (no u8 %: SDCC's costs ~2600 cycles).
static const u8 dead_pick[4] = { BR_T_DEAD, BR_T_DEAD+1, BR_T_DEAD+2, BR_T_DEAD+1 };

// A bud's tile at drawn cell (x, y), or 0.
static u8 bud_tile(u8 x, u8 y) {
    u8 k;
    for (k=0;k<BR_BUDS;++k) {
        if (br_bud_phase[k]==BR_BUD_NONE || br_bud_x[k]!=x || br_bud_y[k]!=y) continue;
        if (br_bud_phase[k]!=BR_BUD_RIPE) return BR_T_BUD;
        // Each hit cracks it wider (#1726).
        return br_bud_hits[k] ? (u8)(BR_T_CRACK-1+br_bud_hits[k]) : BR_T_BUD+1;
    }
    return 0;
}

// A cue on cell (x, y) (briar_snake.c): the burn's fuse, a meal going down,
// the coil a lunge will hit, the stretched neck. 0 = none.
static u8 cue_tile(u8 x, u8 y) {
    u8 k;
    for (k=0;k<br_cue_n;++k)
        if (br_cue_x[k]==x && br_cue_y[k]==y) return br_cue_tile[k];
    return 0;
}

void serpent_body_harden(u8 hard) BANKED {
    VBK_REG=0;
    set_bkg_data(BGT_COLOSSUS_VOID,9,hard ? body_art : vine_art);
}

static u8 body_tile(u8 index, u8 mask) {
    u8 top=!(body_next[index-4]&mask), bottom=!(body_next[index+4]&mask);
    u8 left=!(mask==1 ? body_next[index-1]&128 : body_next[index]&(mask>>1));
    u8 right=!(mask==128 ? body_next[index+1]&1 : body_next[index]&(mask<<1));
    if (top) return BGT_COLOSSUS_VOID+(left ? 5 : right ? 6 : 1);
    if (bottom) return BGT_COLOSSUS_VOID+(left ? 7 : right ? 8 : 2);
    return BGT_COLOSSUS_VOID+(left ? 3 : right ? 4 : 0);
}

// #1843: the first i from `i` up to 63 where a[i] and b[i] differ, or 64. Few
// of the 60 bytes change from one pass to the next, and SDCC walked every one.
// i in A, a in DE, b on the stack, which the callee clears.
static u8 next_diff(u8 i, const u8 *a, const u8 *b) __naked {
    (void)i; (void)a; (void)b;
    __asm
        ld  b, d
        ld  c, e                ; bc = a
        ldhl sp, #2
        ld  e, a                ; e = i
        ld  a, (hl+)
        ld  h, (hl)
        ld  l, a                ; hl = b
        ld  d, #0
        add hl, de
        ld  a, c
        add a, e
        ld  c, a
        ld  a, b
        adc a, d
        ld  b, a
        ld  a, e
        cp  a, #64
        jr  nc, 90202$
    90201$:
        ld  a, (bc)
        xor a, (hl)
        jr  nz, 90202$
        inc bc
        inc hl
        inc e
        bit 6, e
        jr  z, 90201$
    90202$:
        ld  a, e
        pop hl
        pop bc
        jp  (hl)
    __endasm;
}

// The same, for where either is not zero.
static u8 next_any(u8 i, const u8 *a, const u8 *b) __naked {
    (void)i; (void)a; (void)b;
    __asm
        ld  b, d
        ld  c, e                ; bc = a
        ldhl sp, #2
        ld  e, a                ; e = i
        ld  a, (hl+)
        ld  h, (hl)
        ld  l, a                ; hl = b
        ld  d, #0
        add hl, de
        ld  a, c
        add a, e
        ld  c, a
        ld  a, b
        adc a, d
        ld  b, a
        ld  a, e
        cp  a, #64
        jr  nc, 90212$
    90211$:
        ld  a, (bc)
        or  a, (hl)
        jr  nz, 90212$
        inc bc
        inc hl
        inc e
        bit 6, e
        jr  z, 90211$
    90212$:
        ld  a, e
        pop hl
        pop bc
        jp  (hl)
    __endasm;
}

void serpent_body_draw(void) BANKED {
    u8 i, x, y, bit, changed, mask, tile, attr, alive;
    if (serpent_head_index>=MAX_ENTITIES) return;
    alive=entities[serpent_head_index].type==ENT_ENEMY
        && entities[serpent_head_index].ai_data[0]==ENEMY_STONE_SENTINEL
        && entities[serpent_head_index].ai_data[2]==1
        && (entities[serpent_head_index].flags & EF_ACTIVE);
    if (!alive && serpent_tail_visible) {
        serpent_tail_visible=0;
        serpent_body_dirty=1;
    }
    if (body_load) {
        VBK_REG=0;
        serpent_body_harden(br_wall);
        briar_upload_tiles();
        palette_bg_load(6,body_palette);
        serpent_tail_pal_mode=0;
        body_load=0;
    }
    if (!serpent_body_dirty) {
        if (!alive) serpent_tail_active=0;
        return;
    }
    // Dirty bit 1 alone (#1726): only marks moved over standing hedge. The
    // last occupancy still holds, so repaint the touched cells and no more.
    changed=serpent_body_dirty;
    serpent_body_dirty=0;
    br_cue_n=0;
    if (alive && (br_burn_seg|br_gulp|br_stretch|br_snag_seg)) briar_cues_build();
    memset(body_changed,0,68);
    if (changed!=2) {
        memset(body_next,0,68);
        memset(serpent_body_live,0,68);
        memset(serpent_body_rose,0,68);
        if (alive) mark_all();
        for (i=4;(i=next_diff(i,serpent_body_cells,body_next))<64;++i) {
            changed=serpent_body_cells[i]^body_next[i];
            body_changed[i] |= changed|(changed<<1)|(changed>>1);
            body_changed[i-4] |= changed;
            body_changed[i+4] |= changed;
            if (i&3) body_changed[i-1] |= changed<<7;
            if ((i&3)!=3) body_changed[i+1] |= changed>>7;
        }
    }
    for (i=4;(i=next_any(i,body_changed,serpent_body_touch))<64;++i) {
        // Occupancy edges, plus any cell briar_crown.c asked to repaint (a
        // bud, a wither or rose front, a pollen mark set or cleared).
        changed=(body_changed[i]&(serpent_body_cells[i]|body_next[i]))|serpent_body_touch[i];
        serpent_body_touch[i]=0;
        if (!changed) continue;
        y=i>>2;
        x=(i&3)<<3;
        mask=1;
        for (bit=0;bit<8;++bit,++x,mask<<=1) {
            if (!(changed&mask)) continue;
            if (body_next[i]&mask) {
                if (br_cue_n && (tile=cue_tile(x,y))
                    && (tile!=BR_T_VINE || !(serpent_body_live[i]&mask))) {
                    attr=BR_ATTR_BUD;
                } else if (!(serpent_body_live[i]&mask)) {
                    // Withered: dry twigs on the floor (#1467).
                    tile=dead_pick[(u8)(x+y)&3];
                    attr=BR_ATTR_DEAD;
                } else if ((tile=bud_tile(x,y))) {
                    attr=BR_ATTR_BUD;
                } else if (serpent_body_rose[i]&mask) {
                    tile=(u8)(BR_T_ROSE+((x^y)&1));
                    attr=BR_ATTR_BUD;
                } else {
                    tile=body_tile(i,mask);
                    attr=6;
                }
            } else if (serpent_body_pollen[i]&mask) {
                tile=BR_T_POLLEN;
                attr=BR_ATTR_DEAD;
            } else {
                tile=room_tile_at_px((i16)x<<3,(i16)y<<3);
                attr=tile==BGT_WALL ? BGPAL_WALL
                    : tile==BGT_DOOR ? BGPAL_DOOR : BGPAL_FLOOR;
            }
            VBK_REG=0; set_bkg_tiles(x,y,1,1,&tile);
            VBK_REG=1; set_bkg_tiles(x,y,1,1,&attr);
        }
        serpent_body_cells[i]=body_next[i];
    }
    VBK_REG=0;
    if (!alive) serpent_tail_active=0;
}

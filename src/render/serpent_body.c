#pragma bank 15
#include <gb/gb.h>
#include <gb/cgb.h>
#include "game/enemy_ai.h"
#include "game/room.h"
#include "render/palette.h"
#include "render/tiles.h"
#include "game/briar_crown.h"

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
/* GPT Image 2.6 pass: each coil cell is one armoured shield plate (yellow
   rim, magenta face, violet seam and point). Order: centre, top, bottom,
   left, right, top-left, top-right, bottom-left, bottom-right edge. */
static const u8 body_art[144] = {
    0xff,0x7e,0x81,0xff,0x81,0xff,0x81,0xff,0xc3,0x7e,0xe7,0x3c,0x7e,0x99,0x3c,0xc3,
    0xff,0x00,0x81,0xff,0x81,0xff,0x81,0xff,0xc3,0x7e,0xe7,0x3c,0x7e,0x99,0x3c,0xc3,
    0xff,0x7e,0x81,0xff,0x81,0xff,0x81,0xff,0xc3,0x7e,0xe7,0x3c,0x7e,0x99,0xff,0x00,
    0xff,0x7e,0x81,0x7f,0x81,0x7f,0x81,0x7f,0xc3,0x7e,0xe7,0x3c,0xfe,0x19,0xbc,0x43,
    0xff,0x7e,0x81,0xfe,0x81,0xfe,0x81,0xfe,0xc3,0x7e,0xe7,0x3c,0x7f,0x98,0x3d,0xc2,
    0xff,0x00,0x81,0x7f,0x81,0x7f,0x81,0x7f,0xc3,0x7e,0xe7,0x3c,0xfe,0x19,0xbc,0x43,
    0xff,0x00,0x81,0xfe,0x81,0xfe,0x81,0xfe,0xc3,0x7e,0xe7,0x3c,0x7f,0x98,0x3d,0xc2,
    0xff,0x7e,0x81,0x7f,0x81,0x7f,0x81,0x7f,0xc3,0x7e,0xe7,0x3c,0xfe,0x19,0xff,0x00,
    0xff,0x7e,0x81,0xfe,0x81,0xfe,0x81,0xfe,0xc3,0x7e,0xe7,0x3c,0x7f,0x98,0xff,0x00,
};
/* Same four colors as Verdant Hollow's boss OBJ palette, so the coil
   and the hood are one creature. */
static const u16 body_palette[4] = {
    0x0000, 0x3C6A, 0x611B, 0x3BFF
};

void serpent_body_reset(void) BANKED {
    u8 i;
    for (i=0;i<68;++i)
        serpent_body_cells[i]=serpent_body_live[i]=serpent_body_touch[i]
            =serpent_body_rose[i]=serpent_body_pollen[i]=0;
    serpent_body_dirty=body_load=1;
}

static void mark(u8 x, u8 y, u8 seg) {
    u8 bit, at;
    if (!x || x>=27 || !y || y>=16) return;
    bit = (u8)(1 << (x&7));
    at = (u8)((y<<2)+(x>>3));
    body_next[at] |= bit;
    if (seg < br_wither) {
        serpent_body_live[at] |= bit;
        if (seg < br_rose) serpent_body_rose[at] |= bit;
    }
}

// Dead-twig variant by cell (no u8 %: SDCC's costs ~2600 cycles).
static const u8 dead_pick[4] = { BR_T_DEAD, BR_T_DEAD+1, BR_T_DEAD+2, BR_T_DEAD+1 };

// A bud's tile at drawn cell (x, y), or 0.
static u8 bud_tile(u8 x, u8 y) {
    u8 k;
    for (k=0;k<BR_BUDS;++k) {
        if (br_bud_phase[k]==BR_BUD_NONE || br_bud_x[k]!=x || br_bud_y[k]!=y) continue;
        return br_bud_phase[k]==BR_BUD_RIPE ? BR_T_BUD+1 : BR_T_BUD;
    }
    return 0;
}

static u8 body_tile(u8 index, u8 mask) {
    u8 top=!(body_next[index-4]&mask), bottom=!(body_next[index+4]&mask);
    u8 left=!(mask==1 ? body_next[index-1]&128 : body_next[index]&(mask>>1));
    u8 right=!(mask==128 ? body_next[index+1]&1 : body_next[index]&(mask<<1));
    if (top) return BGT_COLOSSUS_VOID+(left ? 5 : right ? 6 : 1);
    if (bottom) return BGT_COLOSSUS_VOID+(left ? 7 : right ? 8 : 2);
    return BGT_COLOSSUS_VOID+(left ? 3 : right ? 4 : 0);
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
        set_bkg_data(BGT_COLOSSUS_VOID,9,body_art);
        briar_upload_tiles();
        palette_bg_load(6,body_palette);
        serpent_tail_pal_mode=0;
        body_load=0;
    }
    if (!serpent_body_dirty) {
        if (!alive) serpent_tail_active=0;
        return;
    }
    serpent_body_dirty=0;
    for (i=0;i<68;++i) body_next[i]=serpent_body_live[i]=serpent_body_rose[i]=body_changed[i]=0;
    if (alive) {
        for (i=1;i<=serpent_tail_visible && i<serpent_tail_count;++i) {
            x=serpent_tail_x[i]>>3;
            y=serpent_tail_y[i]>>3;
            mark(x,y,i);
        }
    }
    for (i=4;i<64;++i) {
        changed=serpent_body_cells[i]^body_next[i];
        if (!changed) continue;
        body_changed[i] |= changed|(changed<<1)|(changed>>1);
        body_changed[i-4] |= changed;
        body_changed[i+4] |= changed;
        if (i&3) body_changed[i-1] |= changed<<7;
        if ((i&3)!=3) body_changed[i+1] |= changed>>7;
    }
    for (i=4;i<64;++i) {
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
                if (!(serpent_body_live[i]&mask)) {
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

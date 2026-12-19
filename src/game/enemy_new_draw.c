#pragma bank 17   // pinned where autobank kept it before #1300 step 4 freed bank 15 (the floor check)
/* Appended OAM for the bank-25 specialists: the 32x32 basilisk bodies, the
   32x32 bomb burst, and fuse/wind-up blast-edge markers. Split from
   enemy_new_ai.c (bank 25 is full); the AI state it reads is shared through
   game/enemy_new_draw.h. */
#include <gb/gb.h>
#include <stddef.h>
#include "core/types.h"
#include "game/enemy_new_ai.h"
#include "game/enemy_new_draw.h"
#include "game/entity.h"
#include "game/room.h"
#include "game/status.h"
#include "render/basilisk_art.h"
#include "render/rime_art.h"
#include "game/player.h"
#include "game/rime_room.h"
#include "game/churn_room.h"
#include "game/crux_room.h"
#include "game/keyhall_room.h"
#include "game/tide_room.h"
#include "game/ferry_room.h"
#include "game/ford_room.h"
#include "game/kite_room.h"
#include "render/tiles.h"
#include "content.h"

BANKREF(nm_extras_draw)

#define PHASE e->ai_data[2]
#define TIMER e->ai_data[1]

extern u8 entity_oam_high;
extern u8 entity_anim_counter;

u8 nm_xo_hi;
static u8 xo;

static u8 is_basilisk(u8 id) {
    return id == ENEMY_LEYBEAM || id == ENEMY_SUN_BASILISK
        || id == ENEMY_NOX_BASILISK;
}

static u8 basilisk_lanes(u8 id) {
    return id == ENEMY_NOX_BASILISK ? 4 : id == ENEMY_SUN_BASILISK ? 3 : 2;
}

/* ---- appended OAM: basilisk bodies, blasts, fuse tells ----
   The shared allocator has already written entities into 4..entity_oam_high.
   These extras go after it (below the fixed 35..39 specialist slots); a
   blast is written before a body so the hazard wins any shortfall. When a
   crowded scene leaves no room they borrow the top of the entity range on
   alternate frames, which is the same fair flicker the allocator uses. */
#define XO_CAP 35

/* The extras never raise entity_oam_high: the allocator would park their
   slots at the top of its next pass, and a frame that overruns VBlank
   between that park and the rewrite below would DMA a missing burst. They
   park their own leftovers instead. */
static void xo_park(u8 from) {
    if (from < entity_oam_high) from = entity_oam_high;
    while (from < nm_xo_hi) {
        shadow_OAM[from].y = 0;
        from++;
    }
    nm_xo_hi = 0;
}

static void xo_begin(u8 need) {
    xo = entity_oam_high;
    if (xo < 4) xo = 4;
    if ((u8)(xo + need) > XO_CAP)
        xo = (entity_anim_counter & 1) ? (u8)(XO_CAP - need) : XO_CAP;
}

/* World-space 8x8 put with per-sprite clipping (slow path). */
static void xo_put(i16 wx, i16 wy, u8 tile, u8 prop) {
    i16 ox = (i16)(wx - (i16)room_camera_x + 8);
    i16 oy = (i16)(wy - (i16)room_camera_y + 16);
    OAM_item_t *it;
    if (xo >= XO_CAP) return;
    if (ox <= 0 || ox >= 168 || oy <= 0 || oy >= 160) return;
    it = &shadow_OAM[xo++];
    it->y = (u8)oy;
    it->x = (u8)ox;
    it->tile = tile;
    it->prop = prop;
}

/* A 4x4 block's tile and attribute bytes, interleaved: xb[2k] is sprite
   k's tile and xb[2k + 1] its attributes, k row-major and already
   mirrored. One array of the old two's 32 bytes. */
static u8 xb[32];

/* #1226: emit the block's visible sprites from xb in SM83. E = x0, D = y0
   (the top-left sprite's OAM x and y), C = the visible columns, B = the
   visible rows (bit k = column or row k). Same writes as the C fast path
   and xo_put's slow path: row-major, each sprite takes the next slot
   until xo reaches XO_CAP. shadow_OAM is 256-aligned (OAM DMA).
   sdcccall(1): xy in DE, masks in BC. */
typedef char xo_emit_layout[(XO_CAP == 35 && sizeof(OAM_item_t) == 4) ? 1 : -1];
static void xo_emit(u16 xy, u16 masks) __naked {
    (void)xy; (void)masks;
    __asm
        ld  a, c
        swap a
        or  a, c
        ld  c, a            ; the column mask in both nibbles: 4 rrc per row
        ld  hl, #_xb
        ld  a, #4
    51001$:                 ; row
        push af
        bit 0, b
        jr  z, 51005$
        push bc
        ld  b, #4
    51002$:                 ; column
        bit 0, c
        jr  z, 51004$
        ld  a, (_xo)
        cp  a, #35          ; XO_CAP
        jr  nc, 51004$
        inc a
        ld  (_xo), a
        dec a
        add a, a
        add a, a            ; 4 * slot
        push bc
        push hl
        ld  c, (hl)         ; tile
        inc hl
        ld  b, (hl)         ; attributes
        ld  l, a
        ld  h, #>_shadow_OAM
        ld  (hl), d         ; y
        inc l
        ld  (hl), e         ; x
        inc l
        ld  (hl), c
        inc l
        ld  (hl), b
        pop hl
        pop bc
    51004$:
        inc hl
        inc hl
        ld  a, e
        add a, #8
        ld  e, a
        rrc c
        dec b
        jr  nz, 51002$
        pop bc
        ld  a, e
        sub a, #32
        ld  e, a            ; back to x0
        jr  51006$
    51005$:                 ; a hidden row: skip its four sprites
        ld  a, l
        add a, #8
        ld  l, a
        adc a, h
        sub a, l
        ld  h, a
    51006$:
        srl b
        ld  a, d
        add a, #8
        ld  d, a
        pop af
        dec a
        jr  nz, 51001$
        ret
    __endasm;
}

/* 4x4 block of OAM from xb at world (wx, wy). A fully visible block that
   fits takes every sprite; an edge block keeps the sprites whose OAM x is
   1..167 and y 1..159, as xo_put clips each one. */
static void xo_block(i16 wx, i16 wy) {
    i16 ox = (i16)(wx - (i16)room_camera_x + 8);
    i16 oy = (i16)(wy - (i16)room_camera_y + 16);
    u8 cm = 0x0F, rm = 0x0F, k;
    if (!(ox >= 1 && ox <= 136 && oy >= 1 && oy <= 128 && xo + 16 <= XO_CAP)) {
        cm = rm = 0;
        for (k = 0; k < 4; ++k) {
            i16 v = (i16)(ox + (i16)(k << 3));
            if (v > 0 && v < 168) cm |= (u8)(1 << k);
            v = (i16)(oy + (i16)(k << 3));
            if (v > 0 && v < 160) rm |= (u8)(1 << k);
        }
    }
    xo_emit((u16)(((u16)(u8)oy << 8) | (u8)ox), (u16)(((u16)rm << 8) | cm));
}

/* ---- M1 Rime chamber: Stone Jagger, Pipes pedestals ---- */
static void xo_quad(i16 wx, i16 wy, u8 t, u8 prop) {
    xo_put(wx, wy, t, prop);
    xo_put(wx + 8, wy, (u8)(t + 1), prop);
    xo_put(wx, wy + 8, (u8)(t + 2), prop);
    xo_put(wx + 8, wy + 8, (u8)(t + 3), prop);
}

static void rime_pedestal(u8 lx, u8 ly, u8 full) {
    i16 x = (i16)((u8)(RIME_X0 + lx) << 3), y = (i16)((u8)(RIME_Y0 + ly) << 3);
    if (full) xo_quad(x, y, RIME_TILE_PIPES, 3 | 0x08);
    else {
        /* Charge taken: only the empty stand remains. */
        xo_put(x, y + 8, (u8)(RIME_TILE_PIPES + 2), 3 | 0x08);
        xo_put(x + 8, y + 8, (u8)(RIME_TILE_PIPES + 3), 3 | 0x08);
    }
}

/* Reset and flip plates are BG switch tiles (#1003), not OBJ quads. */
#define RIME_XO_NEED 15   /* the Crucible's set needs 11 */
#define FERRY_XO_NEED 15
#define FX_PX(lx) ((i16)((u8)(FERRY_X0 + (lx)) << 3))
#define FX_PY(ly) ((i16)((u8)(FERRY_Y0 + (ly)) << 3))
/* Mire Ferry (#996), existing art only: Heart = the HUD heart (red), Star =
   the muzzle burst (gold), lure = the item orb. A key on its stand or in
   hand is the M1 key under its type's icon; a locked door wears the icon. */
static void ferry_draw(void) {
    if (ferry_ped & FERRY_HEART) {
        xo_put(FX_PX(FERRY_PED_HEART_X) + 4, FX_PY(FERRY_PED_Y), SPR_HEART, 4);
        xo_put(FX_PX(FERRY_PED_HEART_X) + 4, FX_PY(FERRY_PED_Y) + 8,
            RIME_TILE_KEY, 4 | 0x08);
    }
    if (ferry_ped & FERRY_STAR) {
        xo_put(FX_PX(FERRY_PED_STAR_X) + 4, FX_PY(FERRY_PED_Y), SPR_FX_MUZZLE, 5);
        xo_put(FX_PX(FERRY_PED_STAR_X) + 4, FX_PY(FERRY_PED_Y) + 8,
            RIME_TILE_KEY, 5 | 0x08);
    }
    if (ferry_lure == 0)
        xo_put(FX_PX(FERRY_PED_LURE_X) + 4, FX_PY(FERRY_PED_Y) + 4,
            SPR_ITEM_ORB, 3);
    else if (ferry_lure == 2) xo_put(ferry_lx, ferry_ly, SPR_ITEM_ORB, 3);
    if (!(ferry_open & FERRY_DOOR_STAR))
        xo_put(FX_PX(FERRY_STAR_X) + 4, FX_PY(FERRY_STAR_Y), SPR_FX_MUZZLE, 5);
    if (!(ferry_open & FERRY_DOOR_HEART_W))
        xo_put(FX_PX(FERRY_HEART_W_X), FX_PY(FERRY_HEART_Y) + 4, SPR_HEART, 4);
    if (!(ferry_open & FERRY_DOOR_HEART_E))
        xo_put(FX_PX(FERRY_HEART_E_X), FX_PY(FERRY_HEART_Y) + 4, SPR_HEART, 4);
    if (ferry_held & FERRY_HEART)
        xo_put(player.x - 3, player.y - 9, SPR_HEART, 4);
    if (ferry_held & FERRY_STAR)
        xo_put(player.x + 11, player.y - 9, SPR_FX_MUZZLE, 5);
}

/* Keywright Hall (rime_live 9), existing art only: Heart = the HUD heart
   (red), Star = the muzzle burst (gold), Moon = the coin in ice blue. A key
   on its stand is the M1 key under its shape's icon; a locked door wears
   the icon; keys in hand ride above the hero. Orbs are the item orb in the
   raised colour: gold for amber, blue for azure. */
#define KH_PX(cx) ((i16)((u8)KEYHALL_TX(cx) << 3))
#define KH_PY(cy) ((i16)((u8)KEYHALL_TY(cy) << 3))
static void kh_icon(i16 x, i16 y, u8 shape) {
    if (shape == KH_HEART) xo_put(x, y, SPR_HEART, 4);
    else if (shape == KH_STAR) xo_put(x, y, SPR_FX_MUZZLE, 5);
    else xo_put(x, y, SPR_COIN, 3);
}
static void kh_stand(u8 cx, u8 cy, u8 shape) {
    if (!(keyhall.peds & shape)) return;
    kh_icon(KH_PX(cx) + 4, KH_PY(cy), shape);
    xo_put(KH_PX(cx) + 4, KH_PY(cy) + 8, RIME_TILE_KEY, (u8)((shape == KH_HEART ? 4
        : shape == KH_STAR ? 5 : 3) | 0x08));
}
static void kh_door(u8 cx, u8 cy, u8 bit, u8 shape) {
    if ((keyhall.opened & bit)
        && !(bit == KH_DOOR_H && (keyhall.flags & KF_SEALED))) return;
    kh_icon(KH_PX(cx) + 4, KH_PY(cy) + 4, shape);
}
static void keyhall_draw(void) {
    u8 orb = keyhall.col ? 3 : 5;
    kh_stand(KH_P_CX, KH_P_CY, KH_HEART);
    kh_stand(KH_S_CX, KH_S_CY, KH_STAR);
    kh_stand(KH_K_CX, KH_K_CY, KH_MOON);
    kh_door(KH_H_CX, KH_H_CY, KH_DOOR_H, KH_HEART);
    kh_door(KH_HC_CX, KH_HC_CY, KH_DOOR_HC, KH_HEART);
    kh_door(KH_S_DOOR_CX, KH_S_DOOR_CY, KH_DOOR_S, KH_STAR);
    kh_door(KH_M_CX, KH_M_CY, KH_DOOR_M, KH_MOON);
    kh_door(KH_MC_CX, KH_MC_CY, KH_DOOR_MC, KH_MOON);
    xo_put(KH_PX(KH_ORB0_CX) + 4, KH_PY(KH_ORB0_CY) + 4, SPR_ITEM_ORB, orb);
    xo_put(KH_PX(KH_ORB1_CX) + 4, KH_PY(KH_ORB1_CY) + 4, SPR_ITEM_ORB, orb);
    if (keyhall.held & KH_HEART) kh_icon(player.x - 5, player.y - 9, KH_HEART);
    if (keyhall.held & KH_STAR) kh_icon(player.x + 4, player.y - 11, KH_STAR);
    if (keyhall.held & KH_MOON) kh_icon(player.x + 13, player.y - 9, KH_MOON);
}

static void rime_draw(void) {
    u8 t = RIME_TILE_JAGGER;
    u8 full = (!rime_charge && !room_freeze_beats) ? 1 : 0;
    /* Frozen: Stop's ice blue. The Jagger never flashes: no hit state. */
    u8 pal = room_freeze_beats ? 3 : 0;
    /* Frost Ford (#994) and Tone Path (#1013): BG tiles only, no actors. */
    if (rime_live == 5 || rime_live == 7) return;
    if (rime_live == 9) { keyhall_draw(); return; }
    if (rime_live == 6) {
        /* Kite Kennel (#995): BG plates; the Kite flies on the Jagger's
           tile (kite_tick copies the Cinder Kite there). It glows ice blue
           at rest and flickers to fire while it breathes. */
        xo_put((i16)(((u8)(KITE_X0 + KITE_CH_X) << 3) + 4), (i16)kite_ky,
            RIME_TILE_JAGGER, (u8)(((kite_breath >> 2) & 1) ? 4 | 0x08
                : 3 | 0x08));
        return;
    }
    if (!room_freeze_beats && !rime_jagger_hold
        && ((entity_anim_counter >> 3) & 1)) t = RIME_TILE_JAGGER_WALK;
    if (rime_charge)
        xo_put(player.x + 4, player.y - 9, RIME_TILE_PIP, 3 | 0x08);
    if (rime_live == 4) {
        /* Turret Churn (#997): no Jagger. One pedestal and the turret's
           aim spark, blinking while it telegraphs. */
        rime_pedestal(CHURN_X0 + CHURN_PED_X - RIME_X0,
            CHURN_Y0 + CHURN_PED_Y - RIME_Y0, full);
        if (churn_hp && (churn_tell & 4))
            xo_put((i16)(((u8)(CHURN_X0 + CHURN_TUR_X) << 3)
                    + (churn_head ? 4 : -4)),
                (i16)(((u8)(CHURN_Y0 + 1) << 3) + (churn_head ? 0 : 4)),
                RIME_TILE_PIP, 5 | 0x08);
        return;
    }
    xo_quad(rime_jx, rime_jy, t, (u8)(pal | 0x08));
    /* Tidewell: the Jagger guards its crossing; the rest is BG tiles but
       the current, which shows itself while the basin is flooded as three
       motes of foam riding it the way it carries a raft. */
    if (rime_live == 8) {
        u8 k, t;
        if (!tide_level) return;
        t = (u8)(entity_anim_counter >> 1);
        for (k = 0; k < 3; ++k) {
            u8 d = (u8)((u8)(t + k * 43) % TIDE_CUR_LEN);
            i16 x, y;
            if (d < (u8)((TIDE_CUR_X1 - TIDE_CUR_X0) << 4)) {
                x = (i16)((u8)TIDE_TX(TIDE_CUR_X0) << 3) + d;
                y = (i16)((u8)TIDE_TY(TIDE_CUR_Y0) << 3);
            } else if (d < (u8)(((TIDE_CUR_X1 - TIDE_CUR_X0)
                    + (TIDE_CUR_Y1 - TIDE_CUR_Y0)) << 4)) {
                x = (i16)((u8)TIDE_TX(TIDE_CUR_X1) << 3);
                y = (i16)((u8)TIDE_TY(TIDE_CUR_Y0) << 3)
                    + (u8)(d - ((TIDE_CUR_X1 - TIDE_CUR_X0) << 4));
            } else {
                x = (i16)((u8)TIDE_TX(TIDE_CUR_X1) << 3)
                    - (u8)(d - (((TIDE_CUR_X1 - TIDE_CUR_X0)
                        + (TIDE_CUR_Y1 - TIDE_CUR_Y0)) << 4));
                y = (i16)((u8)TIDE_TY(TIDE_CUR_Y1) << 3);
            }
            xo_put(x + 4, y + 4, RIME_TILE_PIP, 3 | 0x08);
        }
        return;
    }
    if (rime_live == 3) { ferry_draw(); return; }
    if (rime_live == 2) {
        /* Ember Crucible (#325): one pedestal, the key (on its stand,
           then carried) and the door's matching glyph. */
        rime_pedestal(CRUX_X0 + CRUX_PED_X - RIME_X0,
            CRUX_Y0 + CRUX_PED_Y - RIME_Y0, full);
        if (crux_kx) xo_put(crux_kx, crux_ky, RIME_TILE_KEY, 5 | 0x08);
        if (crux_key != 2)
            xo_put((i16)((u8)(CRUX_X0 + CRUX_DOOR_X) << 3),
                (i16)(((u8)(CRUX_Y0 + CRUX_DOOR_Y) << 3) + 4),
                RIME_TILE_KEY, 5 | 0x08);
        return;
    }
    rime_pedestal(RIME_PED_FOYER_X, RIME_PED_FOYER_Y, full);
    rime_pedestal(RIME_PED_VAULT_X, RIME_PED_VAULT_Y, full);
}

static void basilisk_draw(u8 slot, entity_t *e) {
    static const u8 tier_pal[3] = { 7, 4, 6 };   /* green, red, Void stage */
    u8 base = BAS_TILE_IDLE, prop, k, left;
    u8 pal = tier_pal[(u8)(basilisk_lanes(e->ai_data[0]) - 2)];
    i8 dx = 0, dy = 0;
    if (!(e->flags & EF_ON_SCREEN)) return;
    if (e->ai_data[7] & 1) return;             /* hit flash (allocator ticks it) */
    left = e->ai_data[4] & 1;
    if (PHASE == 0) {
        /* Slither (#322): four beats, one per 1px drift step, so the coil
           moves in time with its own body instead of a global 16-frame
           flap: idle, idle, walk, walk. On an east/west drift the body also
           bobs a pixel across the motion, and idle turns to walk while it
           is raised, which hides that seam. A north/south drift skips the
           bob: along the motion it would turn even 1px steps into 2, 1, 0,
           1. */
        u8 beat = (u8)((e->state_timer >> 3) & 3);
        if ((e->state & 1) && (beat == 1 || beat == 2)) dy = -1;
        if (beat >= 2) base = BAS_TILE_WALK;
    } else if (PHASE == 1) {
        /* Wind-up: rear up, then hold the open-mouth pose for the tell. */
        dy = -1;
        if (TIMER >= 16) base = BAS_TILE_FIRE;
    } else {
        /* Recoil: the first frames of the beam kick the body a pixel away
           from the beam (direction 0 N, 1 E, 2 S, 3 W). */
        static const i8 kick_x[4] = { 0, -1, 0, 1 };
        static const i8 kick_y[4] = { 1, 0, -1, 0 };
        u8 d = (u8)(e->ai_data[3] & 3);
        base = BAS_TILE_FIRE;
        if (TIMER < 6) { dx = kick_x[d]; dy = kick_y[d]; }
    }
    if (PHASE == 1 && (TIMER & 4)) pal = 5;    /* charge strobe: gold */
    if (enemy_status_kind[slot] != QSTATUS_NONE && (entity_anim_counter & 8))
        pal = status_enemy_palette_prop(slot) & 7;
    prop = (u8)(pal | 0x08 | (left ? S_FLIPX : 0));
    {
        u8 *b = xb;
        for (k = 0; k < 16; ++k) {
            *b++ = (u8)(base + (left ? ((k & 0x0C) | (3 - (k & 3))) : k));
            *b++ = prop;
        }
    }
    xo_block(FIX8_TO_INT(e->x) - 8 + dx, FIX8_TO_INT(e->y) - 16 + dy);
}

/* 32x32 burst from one 16x16 GPT quadrant, mirrored four ways. */
static const u8 blast_q[16] = { 0, 1, 1, 0,  2, 3, 3, 2,  2, 3, 3, 2,  0, 1, 1, 0 };
static const u8 blast_f[16] = {
    0, 0, S_FLIPX, S_FLIPX,  0, 0, S_FLIPX, S_FLIPX,
    S_FLIPY, S_FLIPY, S_FLIPX | S_FLIPY, S_FLIPX | S_FLIPY,
    S_FLIPY, S_FLIPY, S_FLIPX | S_FLIPY, S_FLIPX | S_FLIPY };

static void blast_draw(u8 i) {
    u8 t = fb_timer[i], k;
    u8 f = t < 3 ? 0 : t < 8 ? 1 : t < 14 ? 2 : 3;
    u8 *b = xb;
    for (k = 0; k < 16; ++k) {
        *b++ = BLAST_TILE(f, blast_q[k]);
        *b++ = (u8)(BLAST_PAL | 0x08 | blast_f[k]);
    }
    xo_block(fb_x[i] - 16, fb_y[i] - 16);
}

/* Fuse tell: the eight edge points of the exact damage square, corners and
   edge midpoints alternating every 4 frames, bomb flashing faster late. */
static void fuse_tell_at(i16 x, i16 y, u8 left) {
    u8 p = (left < 16 && (left & 2)) ? 5 : 4;
    x -= 4;
    y -= 4;
    if (left & 4) {
        xo_put(x - FUSE_RADIUS, y - FUSE_RADIUS, SPR_FX_IMPACT, p);
        xo_put(x + FUSE_RADIUS, y - FUSE_RADIUS, SPR_FX_IMPACT, p);
        xo_put(x - FUSE_RADIUS, y + FUSE_RADIUS, SPR_FX_IMPACT, p);
        xo_put(x + FUSE_RADIUS, y + FUSE_RADIUS, SPR_FX_IMPACT, p);
    } else {
        xo_put(x - FUSE_RADIUS, y, SPR_FX_IMPACT, p);
        xo_put(x + FUSE_RADIUS, y, SPR_FX_IMPACT, p);
        xo_put(x, y - FUSE_RADIUS, SPR_FX_IMPACT, p);
        xo_put(x, y + FUSE_RADIUS, SPR_FX_IMPACT, p);
    }
}

u8 nm_draw_mask[MAX_ENTITIES / 8], nm_draw_need;
u8 nm_scan_flags, nm_scan_shadow;

// The scan's slot walk (#1226): from slot i, the next active enemy whose
// id is a specialist (VEIL_MAGUS..NOX_BASILISK); 0xFF past the table.
// Specialists are rare, and the C loop spent ~12k clocks a pass stepping
// 32 slots in a crowded Riftwild field. No static for the address: WRAM's
// stack reserve is at its floor.
// sdcccall(1): i in A.
typedef char nm_next_spec_layout[(ENT_ENEMY == 2 && EF_ACTIVE == 0x01
    && MAX_ENTITIES == 32 && sizeof(entity_t) == 28
    && offsetof(entity_t, type) == 0 && offsetof(entity_t, flags) == 1
    && offsetof(entity_t, ai_data) == 17
    && ENEMY_VEIL_MAGUS == 35 && ENEMY_NOX_BASILISK == 43) ? 1 : -1];
static u8 nm_next_spec(u8 i) __naked {
    (void)i;
    __asm
        ld  c, a            ; c = slot
        ld  l, a
        ld  h, #0
        add hl, hl
        add hl, hl
        ld  d, h
        ld  e, l            ; de = 4i
        add hl, hl
        add hl, hl
        add hl, hl          ; hl = 32i
        ld  a, l
        sub a, e
        ld  l, a
        ld  a, h
        sbc a, d
        ld  h, a            ; hl = 28i
        ld  de, #_entities
        add hl, de
    1$:
        ld  a, c
        cp  a, #32          ; MAX_ENTITIES
        jr  nc, 9$
        ld  a, (hl+)        ; type; hl = e + 1
        cp  a, #2           ; ENT_ENEMY
        jr  nz, 7$
        bit 0, (hl)         ; EF_ACTIVE
        jr  z, 7$
        push hl
        ld  de, #16
        add hl, de
        ld  a, (hl)         ; ai_data[0], the enemy id
        pop hl
        sub a, #35          ; ENEMY_VEIL_MAGUS
        cp  a, #9           ; .. ENEMY_NOX_BASILISK
        jr  nc, 7$
        ld  a, c
        ret
    7$:
        ld  de, #27         ; e + 1 -> the next slot
        add hl, de
        inc c
        jr  1$
    9$:
        ld  a, #0xFF
        ret
    __endasm;
}

/* One enemy scan for the whole draw pass (#1194). Six 32-slot scans
   (Basilisk count, specialist check, live beam, Hand shadow and the
   extras' count and draw) were a fifth of a crowded court's frame.
   Nothing in that pass changes an enemy slot: fuse_bombs_tick hurts only
   the hero, and its debris fx take free slots. Every specialist id lies in
   VEIL_MAGUS..NOX_BASILISK. Lives here because bank 25 is full. */
void nm_scan(void) BANKED {
    u8 i, need = 0, flags = 0;
    entity_t *e;
    nm_draw_mask[0] = nm_draw_mask[1] = nm_draw_mask[2] = nm_draw_mask[3] = 0;
    nm_scan_shadow = 0xFF;
    for (i = 0; (i = nm_next_spec(i)) != 0xFF; ++i) {
        u8 id, *mask = &nm_draw_mask[i >> 3], bit = (u8)(1 << (i & 7));
        e = &entities[i];
        id = e->ai_data[0];
        flags |= NM_SCAN_SPEC;
        if (is_basilisk(id)) {
            flags |= NM_SCAN_BAS;
            if (e->hp) {
                flags |= NM_SCAN_BAS_LIVE;
                need += 16;
                *mask |= bit;
            }
        } else if (id == ENEMY_VAULT_HAND) {
            if (PHASE == 3) { if (e->hp) flags |= NM_SCAN_HOLD; }
            else if (PHASE <= 1) nm_scan_shadow = i;   /* the last one wins */
        } else if (id == ENEMY_FUSE_HURLER && PHASE == 3) {
            need += 4;                                 /* wind-up blast edge */
            *mask |= bit;
        }
    }
    nm_scan_flags = flags;
    nm_draw_need = need;
}

void nm_extras_draw(void) BANKED {
    u8 i, need = nm_draw_need, nb = 0, pick;
    entity_t *e;
    for (i = 0; i < FUSE_BOMB_MAX; ++i)
        if (fb_live[i]) {
            if (fb_phase[i] == 2) { need += 16; nb++; }
            else if (fb_phase[i] == 1) need += 4;
        }
    if (rime_live) need += (rime_live == 3) ? FERRY_XO_NEED : RIME_XO_NEED;
    if (!need) { xo_park(4); return; }
    xo_begin(need > 31 ? 31 : need);
    /* Two overlapping blasts share the burst by alternating frames. */
    pick = (nb > 1) ? (u8)(entity_anim_counter & 1) : 0xFF;
    for (i = 0; i < FUSE_BOMB_MAX; ++i) {
        if (!fb_live[i]) continue;
        if (fb_phase[i] == 2) {
            if (pick == 0xFF || pick == i) blast_draw(i);
        } else if (fb_phase[i] == 1) fuse_tell_at(fb_x[i], fb_y[i], fb_timer[i]);
    }
    for (i = 0; i < MAX_ENTITIES / 8; ++i) {
        u8 m = nm_draw_mask[i], slot = (u8)(i << 3);
        for (; m; m >>= 1, ++slot) {
            if (!(m & 1)) continue;
            e = &entities[slot];
            if (is_basilisk(e->ai_data[0])) basilisk_draw(slot, e);
            else
                /* Close-range wind-up shows the same blast edge as a bomb. */
                fuse_tell_at(FIX8_TO_INT(e->x) + 4, FIX8_TO_INT(e->y) + 4,
                    (u8)(28 - TIMER));
        }
    }
    if (rime_live) rime_draw();
    {
        u8 end = xo;
        xo_park(end);
        if (end > entity_oam_high) nm_xo_hi = end;
    }
}


void nm_extras_park(void) BANKED {
    xo_park(4);
}

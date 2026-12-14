#pragma bank 255
/* Appended OAM for the bank-25 specialists: the 32x32 basilisk bodies, the
   32x32 bomb burst, and fuse/wind-up blast-edge markers. Split from
   enemy_new_ai.c (bank 25 is full); the AI state it reads is shared through
   game/enemy_new_draw.h. */
#include <gb/gb.h>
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

/* 4x4 block of OAM. Fully visible blocks take the u8 fast path; edge
   blocks clip per sprite. tiles[] is row-major, already mirrored. */
static void xo_block(i16 wx, i16 wy, const u8 *tiles, const u8 *props) {
    i16 ox = (i16)(wx - (i16)room_camera_x + 8);
    i16 oy = (i16)(wy - (i16)room_camera_y + 16);
    u8 r, c, k = 0;
    if (ox >= 1 && ox <= 136 && oy >= 1 && oy <= 128 && xo + 16 <= XO_CAP) {
        OAM_item_t *it = &shadow_OAM[xo];
        u8 y = (u8)oy;
        for (r = 0; r < 4; ++r, y += 8) {
            u8 x = (u8)ox;
            for (c = 0; c < 4; ++c, ++k, x += 8, ++it) {
                it->y = y;
                it->x = x;
                it->tile = tiles[k];
                it->prop = props[k];
            }
        }
        xo += 16;
        return;
    }
    for (r = 0; r < 4; ++r)
        for (c = 0; c < 4; ++c, ++k)
            xo_put(wx + (i16)(c << 3), wy + (i16)(r << 3), tiles[k], props[k]);
}

static u8 xb_tile[16], xb_prop[16];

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

static void rime_draw(void) {
    u8 t = RIME_TILE_JAGGER;
    u8 full = (!rime_charge && !room_freeze_beats) ? 1 : 0;
    /* Frozen: Stop's ice blue. The Jagger never flashes: no hit state. */
    u8 pal = room_freeze_beats ? 3 : 0;
    /* Frost Ford (#994) and Tone Path (#1013): BG tiles only, no actors. */
    if (rime_live == 5 || rime_live == 7) return;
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
    for (k = 0; k < 16; ++k) {
        xb_tile[k] = (u8)(base + (left ? ((k & 0x0C) | (3 - (k & 3))) : k));
        xb_prop[k] = prop;
    }
    xo_block(FIX8_TO_INT(e->x) - 8 + dx, FIX8_TO_INT(e->y) - 16 + dy,
             xb_tile, xb_prop);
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
    for (k = 0; k < 16; ++k) {
        xb_tile[k] = BLAST_TILE(f, blast_q[k]);
        xb_prop[k] = (u8)(BLAST_PAL | 0x08 | blast_f[k]);
    }
    xo_block(fb_x[i] - 16, fb_y[i] - 16, xb_tile, xb_prop);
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

/* One enemy scan for the whole draw pass (#1194). Six 32-slot scans
   (Basilisk count, specialist check, live beam, Hand shadow and the
   extras' count and draw) were a fifth of a crowded court's frame.
   Nothing in that pass changes an enemy slot: fuse_bombs_tick hurts only
   the hero, and its debris fx take free slots. Every specialist id lies in
   VEIL_MAGUS..NOX_BASILISK. Lives here because bank 25 is full. */
void nm_scan(void) BANKED {
    u8 i, need = 0, flags = 0, bit = 1, *mask = nm_draw_mask;
    entity_t *e = entities;
    mask[0] = mask[1] = mask[2] = mask[3] = 0;
    nm_scan_shadow = 0xFF;
    for (i = 0; i < MAX_ENTITIES; ++i, ++e) {
        u8 id;
        if (!(e->flags & EF_ACTIVE) || e->type != ENT_ENEMY) goto next;
        id = e->ai_data[0];
        if (id < ENEMY_VEIL_MAGUS || id > ENEMY_NOX_BASILISK) goto next;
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
    next:
        bit <<= 1;
        if (!bit) { bit = 1; ++mask; }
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

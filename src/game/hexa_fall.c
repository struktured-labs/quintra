#pragma bank 54   // pinned with its art (render/hexa_ko_art.c): banks 1-31 are full
// Hexa Dragmar's death beat (#1300; the parts art of #1306). The heart dies
// and the five heads are knocked out one at a time, clockwise from the
// Wolfkin: a burst and a shake, the live face is floored and the head's
// broken art (X eyes, cracked) stamped where it was. HEXA_FALL_KO frames
// later it pops: the coil there is drawn again without the head, and
// chunks of it tumble away. The
// heart goes dark and the victory card follows. Before this the 31x31 body
// hard-cut to the card 11 frames after the kill.
//
// The broken art has no VRAM of its own: a head reuses its own idle tiles
// and half of the pose tiles (the halves alternate, gen_hexa_ko_art.py), so
// at most two broken heads show at once. Ids are reused only once nothing on
// screen shows them: the start repaints the whole sanctum idle (no pose cell
// left), a head's face cells are floored before its tiles change, and a
// head pops before the head two after it loads.
// The debris is one OBJ tile in the wolf brood's slot (no brood is alive
// once the heart is open) drawn in the popping head's colours on OBJ 3 (the
// warm shots', all cleared by the kill).
#include <gb/gb.h>
#include <gb/cgb.h>

#include "core/types.h"
#include "audio/sfx.h"
#include "game/boss_arena.h"
#include "game/boss_doom.h"
#include "game/entity.h"
#include "game/hexa_boss.h"
#include "game/hexa_brood_art.h"
#include "game/hexa_fall.h"
#include "game/room.h"
#include "render/hexa_bg.h"
#include "render/hexa_ko_art.h"
#include "render/hexa_sanctum_art.h"
#include "render/palette.h"
#include "render/tiles.h"

u8 hexa_fall_t;

// Clockwise from the top-left: Wolfkin, Corvin, Vespine, Picsean, Sauran.
static const u8 order[HEXA_KO_HEADS] = HEXA_KO_ORDER;
static const u8 limb_x[6] = HEXA31_LIMB_X;
static const u8 limb_y[6] = HEXA31_LIMB_Y;
// Four chunks a head: x and y speeds in pixels per 4 frames, up and out.
static const i8 chunk_vx[4] = { -3, -1, 1, 3 };
static const i8 chunk_vy[4] = { -4, -6, -6, -4 };
#define DEBRIS_TILE 22   // hexa_brood_tile_idle[0], the wolf pup's
#define DEBRIS_PAL 3

static void cell(u8 x, u8 y, u8 tile, u8 attr) {
    u8 mx = ROOM_BG_MAP_X(x), my = ROOM_BG_MAP_Y(y);
    VBK_REG = 0;
    set_bkg_tile_xy(mx, my, tile);
    VBK_REG = 1;
    set_bkg_tile_xy(mx, my, attr);
    VBK_REG = 0;
}

// Head h's live face goes to floor, then its broken art's tiles are loaded
// into the ids the face used.
static void floor_and_load(u8 h) {
    u8 i, n;
    const u8 *ids;
    const u8 *src;
    for (i = hexa_ko_floor_ofs[h]; i < hexa_ko_floor_ofs[h + 1]; ++i)
        cell(hexa_ko_floor[(u16)i << 1], hexa_ko_floor[((u16)i << 1) + 1],
             HEXA_KO_FLOOR_ID, HEXA_KO_FLOOR_ATTR);
    n = (u8)(hexa_ko_tile_ofs[h + 1] - hexa_ko_tile_ofs[h]);
    ids = &hexa_ko_ids[(u16)hexa_ko_tile_ofs[h] << 1];
    src = &hexa_ko_tiles[(u16)hexa_ko_tile_ofs[h] << 4];
    for (i = 0; i < n; ++i) {
        VBK_REG = ids[1];
        set_bkg_data(ids[0], 1, src);
        ids += 2;
        src += 16;
    }
    VBK_REG = 0;
}

// Head h's broken art over its CELLS x CELLS box, or, when it pops, the
// idle coil there with the face gone. An id of 0xFF is floor.
static void stamp(u8 h, u8 pop) {
    u8 x, y, ox = hexa_ko_origin[(u8)(h << 1)], oy = hexa_ko_origin[(u8)((u8)(h << 1) + 1)];
    const u8 *m = &(pop ? hexa_ko_pop : hexa_ko_map)[(u16)h * (HEXA_KO_CELLS * HEXA_KO_CELLS * 2)];
    for (y = 0; y < HEXA_KO_CELLS; ++y)
        for (x = 0; x < HEXA_KO_CELLS; ++x, m += 2) {
            if (m[0] == 0xFF) cell((u8)(ox + x), (u8)(oy + y), HEXA_KO_FLOOR_ID, HEXA_KO_FLOOR_ATTR);
            else cell((u8)(ox + x), (u8)(oy + y), m[0], m[1]);
        }
}

void hexa_fall_start(void) BANKED {
    hexa_fall_t = 1;
    boss_doom_cancel_now();          // #1586: a kill in the omen
    // Every cell idle (no pose, no lit coil or floor mark): the ids the
    // broken art reuses are then shown only by the faces it floors first.
    hexa_bg_paint();
    set_sprite_data(DEBRIS_TILE, 1, hexa_ko_debris);
    hexa_bg_core_blink(0);
}


void hexa_fall_tick(void) BANKED {
    u8 t = hexa_fall_t, k, h, d;
    if (!t) return;
    if (t >= HEXA_FALL_END) {
        // Over: let the sanctum go as hexa_boss_draw does at a kill, here
        // because the kill's rewards may have taken the core's slot.
        hexa_fall_t = 0;
        hexa_boss_active = 0;
        palette_bg_lock = 0;
        boss_arena_body_end();
        boss_arena_end();
        return;
    }
    hexa_fall_t = (u8)(t + 1);
    // The dying heart flickers until the last head pops, then goes dark.
    if (t < HEXA_FALL_DARK) {
        if ((t & 3) == 0) hexa_bg_core_blink((t & 4) ? 1 : 0);
    } else if (t == HEXA_FALL_DARK) {
        hexa_bg_core_blink(1);
    }
    if (t < HEXA_FALL_HEAD0) return;
    for (k = 0; k < HEXA_KO_HEADS; ++k) {
        u8 at = (u8)(HEXA_FALL_HEAD0 + k * HEXA_FALL_GAP);
        if (t < at) break;
        d = (u8)(t - at);
        h = order[k];
        if (d == 0) {            // knocked out
            fx_spawn(SPR_FX_IMPACT, 1, (i16)limb_x[h] - 4, (i16)limb_y[h] - 4, 12);
            room_shake(1, 6);
            sfx_play(SFX_HIT);
        } else if (d == 2) {
            floor_and_load(h);
        } else if (d == 3) {
            stamp(h, 0);
        } else if (d == HEXA_FALL_KO) {   // it pops into chunks
            stamp(h, 1);
            palette_obj_load(DEBRIS_PAL, &hexa_ko_pal[(u8)(h << 2)]);
            room_shake(2, 10);
            sfx_play(SFX_DEATH);
        }
    }
}

u8 hexa_fall_draw(u8 oam, u8 end) BANKED {
    u8 t = hexa_fall_t, d, h, i, k, flip;
    i16 x, y;
    for (k = 0; k < HEXA_KO_HEADS; ++k) {
        u8 at = (u8)(HEXA_FALL_HEAD0 + HEXA_FALL_KO + k * HEXA_FALL_GAP);
        if (t < at) break;
        d = (u8)(t - at);
        if (d >= HEXA_FALL_DEBRIS) continue;
        h = order[k];
        flip = (d & 4) ? (S_FLIPX | S_FLIPY) : 0;
        for (i = 0; i < 4 && oam < end; ++i) {
            // Up and out, then falling: v*d/4 plus a gravity of d*d/16.
            x = (i16)limb_x[h] - 4 + (i16)((i16)chunk_vx[i] * d / 4);
            y = (i16)limb_y[h] - 4 + (i16)((i16)chunk_vy[i] * d / 4) + (i16)((u16)d * d / 16);
            x -= room_camera_x;
            y -= room_camera_y;
            if (x < -8 || x >= 160 || y < -8 || y >= 144) continue;
            set_sprite_tile(oam, DEBRIS_TILE);
            set_sprite_prop(oam, (u8)(DEBRIS_PAL | flip));
            move_sprite(oam, (u8)(x + 8), (u8)(y + 16));
            oam++;
        }
    }
    return oam;
}

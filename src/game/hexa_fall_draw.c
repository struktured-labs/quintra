#pragma bank 47   /* pinned: hexa_fall.c's bank has no room */
// The chunks of Hexa Dragmar's death beat. See hexa_fall.c.
#include <gb/gb.h>
#include <gb/cgb.h>

#include "core/types.h"
#include "game/hexa_fall.h"
#include "game/room.h"
#include "render/hexa_bg.h"
#include "render/hexa_ko_art.h"
#include "render/hexa_sanctum_art.h"

static const u8 order[HEXA_KO_HEADS] = HEXA_KO_ORDER;
static const u8 limb_x[6] = HEXA31_LIMB_X;
static const u8 limb_y[6] = HEXA31_LIMB_Y;
// Four chunks a head: x and y speeds in pixels per 4 frames, up and out.
static const i8 chunk_vx[4] = { -3, -1, 1, 3 };
static const i8 chunk_vy[4] = { -4, -6, -6, -4 };

u8 hexa_fall_draw(u8 oam, u8 end) BANKED {
    u8 t = hexa_fall_t, d, i, k, flip, hx, hy;
    i16 x, y;
    for (k = 0; k <= HEXA_KO_HEADS; ++k) {     // the heart is the last
        u8 at = (u8)(HEXA_FALL_HEAD0 + HEXA_FALL_KO + k * HEXA_FALL_GAP);
        if (t < at) break;
        d = (u8)(t - at);
        if (d >= HEXA_FALL_DEBRIS) continue;
        if (k == HEXA_KO_HEADS) { hx = HEXA31_HEART_X; hy = HEXA31_HEART_Y; }
        else { hx = limb_x[order[k]]; hy = limb_y[order[k]]; }
        flip = (d & 4) ? (S_FLIPX | S_FLIPY) : 0;
        for (i = 0; i < 4 && oam < end; ++i) {
            // Up and out, then falling: v*d/4 plus a gravity of d*d/16.
            x = (i16)hx - 4 + (i16)((i16)chunk_vx[i] * d / 4);
            y = (i16)hy - 4 + (i16)((i16)chunk_vy[i] * d / 4) + (i16)((u16)d * d / 16);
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

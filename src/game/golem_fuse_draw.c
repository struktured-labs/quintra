#pragma bank 62   /* pinned: with its tiles (render/golem_giant_gen.c) */
// The giant fist on screen and under fire (#1742), from golem_fuse.c.
#include <gb/gb.h>

#include "core/types.h"
#include "game/entity.h"
#include "game/golem_fuse.h"
#include "game/golem_huge.h"
#include "game/player.h"
#include "game/room.h"
#include "game/run_state.h"
#include "game/sun_golem.h"
#include "render/tiles.h"

#define EASY RUN_IS_EASY()
#define S(i)  (sun_state[i])

u8 golem_fuse_shot(const entity_t *shot) BANKED {
    i16 x = S(SS_FUSE_X), y = S(SS_FUSE_Y);
    return sg_fuse == FU_STUCK
        && shot->x + (shot->hitbox >> 4) > x && shot->x < x + SG_GIANT
        && shot->y + (shot->hitbox & 15) > y && shot->y < y + SG_GIANT;
}

u8 golem_fuse_draw(u8 oam, u8 prop) BANKED {
    u8 r, c;
    i16 x = (i16)S(SS_FUSE_X) - room_camera_x + 8, y = (i16)S(SS_FUSE_Y) - room_camera_y + 16;
    // Held still before the charge, it shakes.
    if (sg_fuse == FU_AIM && S(SS_FUSE_T) <= SG_FUSE_LOCK && (S(SS_FUSE_T) & 2)) x++;
    for (r = 0; r < 4; ++r)
        for (c = 0; c < 4; ++c, ++oam) {
            i16 cx = x + (i16)(c << 3);
            if (cx <= 0 || cx >= 168) { hide_sprite(oam); continue; }
            set_sprite_tile(oam, (u8)(40 + (r << 2) + c));
            set_sprite_prop(oam, prop);
            move_sprite(oam, (u8)cx, (u8)(y + (r << 3)));
        }
    return oam;
}

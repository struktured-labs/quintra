#pragma bank 58   /* with the heads' rules (hexa_heads.c) */
// Hexa Dragmar's markers and a stunned head's stars. See hexa_tell.h.
#include <gb/gb.h>

#include "core/types.h"
#include "game/boss_arena.h"
#include "game/entity.h"
#include "game/hexa_boss.h"
#include "game/hexa_heads.h"
#include "game/room.h"
#include "render/hexa_tell.h"
#include "render/tiles.h"

#define tx hexa_aim_x
#define ty hexa_aim_y

// The arena's down arrow (OBJ bank 0), bobbing two pixels, in OBJ 7's solid
// golds (enemy_hexa.c tele_obj); the edge arrows, dark with a white rim, are
// for what is off screen.
static u8 marker(u8 oam, i16 wx, i16 wy) {
    i16 x = wx - room_camera_x + 8, y = wy - room_camera_y + 16;
    if (entity_anim_counter & 8) y -= 2;
    if (x < 1 || x > 167 || y < 9 || y > ROOM_VIEW_H_PX + 8) return oam;
    set_sprite_tile(oam, ARENA_CUE_TILE);
    set_sprite_prop(oam, 7);
    move_sprite(oam, (u8)x, (u8)y);
    return (u8)(oam + 1);
}

// Stars round a stunned head: three, a third of the ring apart.
static const i8 star_x[12] = { 14, 12, 7, 0, -7, -12, -14, -12, -7, 0, 7, 12 };
static const i8 star_y[12] = { 0, 2, 4, 5, 4, 2, 0, -2, -4, -5, -4, -2 };

static u8 stars(u8 oam) {
    u8 k, i = (u8)((entity_anim_counter >> 2) % 12);
    i16 x, y;
    // About to wake, they flicker.
    if (hexa_head_t < HEXA_WAKE_TICKS && hexa_head_t && (entity_anim_counter & 4)) return oam;
    for (k = 0; k < 3; ++k) {
        x = (i16)tx - 4 + star_x[i] - room_camera_x + 8;
        y = (i16)ty - 18 + star_y[i] - room_camera_y + 16;
        i += 4;
        if (i > 11) i -= 12;
        if (x < 1 || x > 167 || y < 9 || y > ROOM_VIEW_H_PX + 8) continue;
        set_sprite_tile(oam, SPR_FX_IMPACT);
        set_sprite_prop(oam, 5);
        move_sprite(oam++, (u8)x, (u8)y);
    }
    return oam;
}

u8 hexa_tell_draw(u8 oam) BANKED {
    u8 k;
    if (hexa_heart_open || hexa_head_open != HEXA_NO_HEAD) {
        if (hexa_heart_open) return marker(oam, (i16)tx - 4, (i16)ty - 24);
        k = oam;
        if ((u8)(ty - room_camera_y) < 38) {
            // At the top of the view there is no room above: from below.
            oam = marker(oam, (i16)tx - 4, (i16)ty + 26);
            if (oam != k) set_sprite_prop(k, 7 | S_FLIPY);
        } else oam = marker(oam, (i16)tx - 4, (i16)ty - 34);
        return stars(oam);
    }
    for (k = 0; k < HEXA_BROOD_CAP; ++k) {
        const entity_t *b;
        if (hexa_brood_slot[k] == 0xFF) continue;
        b = &entities[hexa_brood_slot[k]];
        if (!(b->flags & EF_ON_SCREEN)) continue;
        if ((u8)((u8)b->y - room_camera_y) < 12) {
            // At the top of the view there is no room above: from below.
            u8 at = oam;
            oam = marker(oam, (i16)b->x + 4, (i16)b->y + 13);
            if (oam != at) set_sprite_prop(at, 7 | S_FLIPY);
        } else oam = marker(oam, (i16)b->x + 4, (i16)b->y - 11);
    }
    return oam;
}

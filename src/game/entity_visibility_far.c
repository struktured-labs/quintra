#pragma bank 41   /* pinned: banks 1-31 are full (CLAUDE.md) */
// EF_ON_SCREEN for scrolling fields: the camera-sector refresh and the
// per-body refresh a teleport needs (#1255). Banked out of bank 7, which
// sits at its emergency floor.
#include <gb/gb.h>

#include "core/types.h"
#include "game/entity.h"
#include "game/room.h"
#include "content.h"
#include "game/boss_arena.h"
#include "render/large_boss.h"

// Scrolling-field bodies persist across a 248x248 district, but should not
// march or shoot from an unseen camera sector. The shared flag gates AI,
// collision, and OAM allocation until exploration reaches that cluster.
//
// entity_update_all() refreshes it only when the camera enters a new 16px
// sector. Cover every camera position inside that sector, not only the exact
// boundary position at which the refresh happened. Otherwise a camera that
// settles later in the same sector can visibly expose an enemy while leaving
// EF_ON_SCREEN clear forever. Signed bounds avoid wrapping the padded
// east/south edge of a 248px district.
//
// #1255: a Colossus is judged by its body, not its anchor point. Its art
// spans x-8..x+40 and y-8..y+40 (6x4 or 4x6 grid, or the Void Lord's core),
// so an anchor just past the padded edge still leaves most of the body in
// view: drawn by nothing, hit by nothing, while its pattern keeps firing.
// left/top: the padded view's top-left corner; the view is
// ROOM_VIEW_W_PX x ROOM_VIEW_H_PX, padded 15 px on every side.
static void visibility_apply(entity_t *e, i16 left, i16 top) {
    i16 x = FIX8_TO_INT(e->x);
    i16 y = FIX8_TO_INT(e->y);
    i16 x1 = x + 1, y1 = y + 1;
    if (e->ai_data[0] == ENEMY_STONE_SENTINEL && (e->ai_data[3] & 1)) {
        x -= 8; y -= 8; x1 = x + 48; y1 = y + 48;
    }
    if (x1 > left && x < left + ROOM_VIEW_W_PX + 30
        && y1 > top && y < top + ROOM_VIEW_H_PX + 30)
        e->flags |= EF_ON_SCREEN;
    else
        e->flags &= (u8)~EF_ON_SCREEN;
}

void entity_refresh_world_visibility(void) BANKED {
    u8 i;
    i16 left = (i16)room_camera_x - 15;
    i16 top = (i16)room_camera_y - 15;
    i16 right = (i16)room_camera_x + ROOM_VIEW_W_PX + 15;
    i16 bottom = (i16)room_camera_y + ROOM_VIEW_H_PX + 15;
    for (i = 0; i < MAX_ENTITIES; ++i) {
        entity_t *e = &entities[i];
        i16 x, y;
        if (!(e->flags & EF_ACTIVE) || e->type != ENT_ENEMY) continue;
        // A Colossus takes the body test; every other body keeps the
        // anchor test inline, at the old loop's cost.
        if (e->ai_data[0] == ENEMY_STONE_SENTINEL && (e->ai_data[3] & 1)) {
            // A part body's anchor stays live wherever the camera is: its
            // parts are struck and drawn by their own world boxes (#1301).
            if (i == large_boss_index && ARENA_BODY) e->flags |= EF_ON_SCREEN;
            else visibility_apply(e, left, top);
            continue;
        }
        x = FIX8_TO_INT(e->x);
        y = FIX8_TO_INT(e->y);
        if (x >= left && x < right && y >= top && y < bottom)
            e->flags |= EF_ON_SCREEN;
        else
            e->flags &= (u8)~EF_ON_SCREEN;
    }
}

// #1255: a body that teleports (a boss blink) must not keep the flag it had
// at its old place until the camera next changes sector. Recompute it on the
// tick of the jump. A room that fits the view never uses the flag for
// culling, so it is left alone there.
void entity_refresh_visibility_of(entity_t *e) BANKED {
    if (room_world_width <= ROOM_VIEW_W_PX
        && room_world_height <= ROOM_VIEW_H_PX) return;
    if (ARENA_BODY && e == &entities[ARENA_BODY_SLOT]) return;   // #1301
    visibility_apply(e, (i16)room_camera_x - 15, (i16)room_camera_y - 15);
}

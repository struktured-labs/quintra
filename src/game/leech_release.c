#pragma bank 36
// Banks 1-34 are full or nearly so; new files live in bank 32 and up.
//
// The Gloam Leech's dash release (moved out of enemy_ai.c, bank 2, which
// sits on its floor; #769). A dash shakes a latched Leech loose; this puts
// it back on legal floor beside the hero.
#include <gb/gb.h>

#include "core/types.h"
#include "game/entity.h"
#include "game/leech_release.h"
#include "game/player.h"
#include "game/room.h"

// The box is probed every 6 px (x and y + 1, 7, 13): its four corners are
// 12 px apart, so a one-tile pillar between them passed, and a Leech shaken
// loose beside a pillar column was put inside it, where it can never step
// out (lane1 QA sweep, rime room 32, seed 0x0BADF00D).
static u8 leech_release_place(entity_t *e, i16 nx, i16 ny) {
    u8 dx, dy;
    if (nx < 8 || ny < 8
        || nx + 13 >= (i16)room_world_width
        || ny + 13 >= (i16)room_world_height) return 0;
    for (dy = 1; dy <= 13; dy += 6)
        for (dx = 1; dx <= 13; dx += 6)
            if (!room_tile_walkable(room_tile_at_px(nx + dx, ny + dy)))
                return 0;
    e->x = FIX8(nx);
    e->y = FIX8(ny);
    return 1;
}

void leech_release(entity_t *e) BANKED {
    i16 nx = (i16)player.x + 4;
    i16 ny = (i16)player.y + 1;
    // A dash can detach a Leech while the champion occupies a door-edge
    // pixel. Clamp its usual riding position back to the legal navigation
    // band, then try nearby real floor before leaving it behind.
    if (nx < 8) nx = 8;
    if (ny < 8) ny = 8;
    // We only need to repair the impossible top/left attachment release.
    // At a normal in-bounds release preserve the exact former position and
    // timing of every chaser; this avoids changing unrelated route entropy.
    if (leech_release_place(e, nx, ny)) return;
    if (leech_release_place(e, nx + 16, ny)) return;
    if (leech_release_place(e, nx - 16, ny)) return;
    if (leech_release_place(e, nx, ny + 16)) return;
    (void)leech_release_place(e, nx, ny - 16);
}

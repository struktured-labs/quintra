#pragma bank 38   /* pinned: banks 1-31 are full (CLAUDE.md) */

#include <gb/gb.h>

#include "core/types.h"
#include "game/basilisk_place.h"
#include "game/entity.h"
#include "game/room.h"

/* Body-aware placement for the Ley/Sun/Nox Basilisk (#1176). The whole
   32x32 body (x-8..x+23, y-16..y+15) stays on floor, and the coil
   (x..x+15, y..y+15) obeys the hero's rule, as every ground walker's step
   does (enemy_try_step). The old five samples sat 24 px apart and 3-4 px
   inside the box, so drift walked the coil 3 px into a court's south wall
   (stage 3 room 42, seed C0FFEE01) where the champion could not reach it.
   Sampling every 8 px leaves no tile between two probes, so a one-tile
   pillar inside the body is caught too (#1185). */
static const i8 bas_col[5] = { -8, 0, 8, 16, 23 };
static const i8 bas_row[5] = { -16, -8, 0, 8, 15 };

u8 basilisk_body_clear(i16 x, i16 y) BANKED {
    u8 c, r;
    if (x < 16 || y < 24) return 0;
    if (x + 23 >= (i16)room_world_width
        || y + 15 >= (i16)room_world_height) return 0;
    for (r = 0; r < 5; ++r)
        for (c = 0; c < 5; ++c)
            if (!room_tile_walkable(room_tile_at_px(x + bas_col[c],
                                                    y + bas_row[r])))
                return 0;
    return room_player_position_clear(x, y);
}

/* A spawn whose body overlaps a wall moves to the nearest clear spot,
   searched in 8 px rings out to 64 px; the old eight fixed nudges could all
   fail and leave the body in place. If none is clear the body stays put:
   drift only ever steps onto clear spots. */
void basilisk_settle(entity_t *e, i16 x, i16 y) BANKED {
    i16 r, d;
    if (basilisk_body_clear(x, y)) return;
    for (r = 8; r <= 64; r += 8) {
        for (d = -r; d <= r; d += 8) {
            i16 cx[4], cy[4];
            u8 k;
            cx[0] = x + d; cy[0] = y + r;     /* south edge first */
            cx[1] = x + d; cy[1] = y - r;
            cx[2] = x - r; cy[2] = y + d;
            cx[3] = x + r; cy[3] = y + d;
            for (k = 0; k < 4; ++k) {
                if (basilisk_body_clear(cx[k], cy[k])) {
                    e->x = FIX8(cx[k]);
                    e->y = FIX8(cy[k]);
                    return;
                }
            }
        }
    }
}

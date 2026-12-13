#pragma bank 40
// #1059: Rift Ooze split placement. A split seeded both crawler fragments
// on the Ooze's top-left tile, which can be a hedge or wall when the Ooze
// dies against one (stage-4 court, run seed 0xFACEB00C). The embedded
// fragment could neither move nor be shot and held the court's seal for good.
// Bank 40: bank 6 (enemy_ooze.c) and bank 3 (combat.c) are nearly full.
#include <gb/gb.h>

#include "core/types.h"
#include "game/enemy_ai.h"
#include "game/entity.h"

// True when the fragment's pose is one enemy_try_step itself would allow
// (feet and faces clear, inside the world, outside the pocket keep zones).
// enemy_try_step(e, 0, 0) moves nothing; x/y are kept only so a refused
// pose cannot leave a stale write behind.
u8 ooze_fragment_pose_ok(u8 slot) BANKED {
    entity_t *e = &entities[slot];
    fix8_t x = e->x, y = e->y;
    u8 ok = enemy_try_step(e, 0, 0);
    e->x = x;
    e->y = y;
    return ok;
}

// Keep the seed tile when it is legal, else take the first legal tile in
// square rings up to three tiles out. 0: nowhere legal; drop the fragment.
// Rare and bounded: at most 49 poses, a frame or two only when the Ooze
// dies boxed in.
u8 ooze_fragment_settle(u8 slot) BANKED {
    entity_t *e = &entities[slot];
    i16 x0 = FIX8_TO_INT(e->x), y0 = FIX8_TO_INT(e->y);
    u8 r, i, j;
    for (r = 0; r <= 3; ++r) {
        for (j = 0; j <= (u8)(r * 2); ++j) {
            for (i = 0; i <= (u8)(r * 2); ++i) {
                if (i && i != r * 2 && j && j != r * 2) continue;
                e->x = FIX8(x0 + ((i16)i - r) * 8);
                e->y = FIX8(y0 + ((i16)j - r) * 8);
                if (ooze_fragment_pose_ok(slot)) return 1;
            }
        }
    }
    e->x = FIX8(x0);
    e->y = FIX8(y0);
    return 0;
}

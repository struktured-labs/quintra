#pragma bank 36   /* pinned: see bullet_kit.h for the kit's banks */
// A curtain in the air (#1766, bullet_curtain.c): its stream, and its ring, a
// bullet a pass. Each new bullet counts the whole entity table, so thirteen at
// once cost a 36 fps half-second, and two a pass still 42 in Harkstone's Choir.
#include <gb/gb.h>

#include "game/bullet_kit.h"
#include "game/run_state.h"

void kit_curtain_tick(void) BANKED {
    kit_stream_tick(ct_x, ct_y);
    if (!ct_ring) return;
    --ct_ring;
    // KIT_PETAL on every other bullet, as kit_ring's.
    kit_shot(ct_x, ct_y, ct_a, (ct_ring & 1u) ? (u8)(ct_style & 15u) : ct_style);
    ct_a += RUN_IS_EASY() ? 4 : 2;
}

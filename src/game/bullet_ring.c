#pragma bank 26   /* pinned: bank 23 (bullet_patterns.c) had no room for it */
// The bullet kit's ring and fan (#1766): see bullet_kit.h.
#include <gb/gb.h>

#include "game/bullet_kit.h"
#include "game/run_state.h"

void kit_ring(u8 x, u8 y, u8 angle, u8 step, u8 n, u8 style) BANKED {
    u8 k = 0, end = n;
    if ((u8)(step * n) >= 32u) {
        k = RUN_IS_EASY() ? KIT_GAP + 2u : KIT_GAP + 1u;
        end = (u8)(n + 1u - k);
    } else angle = (u8)(angle - (u8)((u8)(step * (u8)(n - 1u)) >> 1));
    angle = (u8)(angle + (u8)(step * k));
    for (; k < end; ++k) {
        kit_shot(x, y, angle, (style & KIT_PETAL) && !(k & 1u)
            ? (u8)(style & (u8)~KIT_PETAL) : style);
        angle = (u8)(angle + step);
    }
}

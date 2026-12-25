#pragma bank 47   /* pinned by bank-map.txt; no room beside kiln_pack.c (15) */
// A Kilnback's aimed shot (#1752) and the pincer's marks (#1753). See
// kiln_pack.h.
#include <gb/gb.h>

#include "core/types.h"
#include "game/boss_projectile.h"
#include "game/enemy_ai.h"
#include "game/entity.h"
#include "game/finale_acts.h"
#include "game/kiln_pack.h"
#include "game/player.h"
#include "game/run_state.h"

void kiln_pack_shoot(u8 i, u8 damage) BANKED {
    i16 x = (i16)cinder_pack_x[i] + 8, y = (i16)cinder_pack_y[i] + 8;
    i16 dx = player.x + 8 - x, dy = player.y + 12 - y;
    u8 slot;
    // Point-blank there is no time to step aside: that body skips its turn.
    if ((u16)(dx + KP_NEAR) < 2 * KP_NEAR && (u16)(dy + KP_NEAR) < 2 * KP_NEAR) return;
    slot = aim32(dx, dy);
    slot = boss_projectile_spawn(x, y, slot, BOSS_SHOT_LANE, 0, damage);
    if (slot != 0xFF) entities[slot].state = RUN_IS_EASY() ? 1 : 2;
}

// KP_PINCER: files on both flanks of the hero, on his row. Above and below
// that one row stay open. Each Kilnback takes the flank it already stands on
// while that has room, so few cross over the hero to get there.
void kiln_pincer_form(u8 px, u8 py) BANKED {
    u8 i, bit, right = 64, left = 64;
    u8 full = cinder_pack_alive > 2 ? 81 : 64;   // the last mark on a flank
    if (!cinder_timer) kp_flip = 0;
    kp_x = px < 28 ? 28 : px > 180 ? 180 : px;
    py -= 2;
    if (py < KP_TOP) py = KP_TOP;
    else if (py > KP_BOTTOM) py = KP_BOTTOM;
    for (i = 0, bit = 1; i < cinder_pack_alive; ++i, bit <<= 1) {
        kp_gy[i] = py;
        if (!cinder_timer && (cinder_pack_x[i] > px || left > full) && right <= full)
            kp_flip |= bit;
        if (kp_flip & bit) {
            kp_gx[i] = kp_x > (u8)(KP_RIGHT - right) ? KP_RIGHT : (u8)(kp_x + right);
            right += 17;
        } else {
            kp_gx[i] = kp_x < (u8)(KP_LEFT + left) ? KP_LEFT : (u8)(kp_x - left);
            left += 17;
        }
    }
}

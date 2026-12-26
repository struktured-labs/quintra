#pragma bank 16   /* pinned: hexa_curtain_aim.c's bank has no room */
// The heads a Hexa curtain comes from, and their mouths (#1765). See
// hexa_curtain.h.
#include <gb/gb.h>

#include "audio/sfx.h"
#include "core/types.h"
#include "game/hexa_boss.h"
#include "game/hexa_curtain.h"
#include "game/player.h"
#include "render/hexa_bg.h"
#include "render/hexa_sanctum_art.h"

static const u8 head_x[HEXA_BG_LIMBS] = HEXA31_LIMB_X;
static const u8 head_y[HEXA_BG_LIMBS] = HEXA31_LIMB_Y;

static u8 apart(u8 a, u8 b) { return (a > b ? (u8)(a - b) : (u8)(b - a)) >> 1; }

void hexa_curtain_mouths(u8 pose) BANKED {
    // Heads fire in 0, 2, 4 and 5 (hexa_curtain.c beats), two of them in 2.
    if (!((1u << hexa_curtain_n) & 0x35u)) return;
    hexa_bg_pose(hc_from[1], pose);
    if (hexa_curtain_n == 2) hexa_bg_pose(hc_from[2], pose);
}

void hexa_curtain_pick(void) BANKED {
    u8 k, d, d1 = 255, d2 = 255;
    hc_from[1] = hc_from[2] = 5;         // no head stands: the tail (#1818)
    for (k = 0; k < 5; ++k) {
        if (hexa_limb_state[k] == HEXA_LIMB_BROKEN) continue;
        d = (u8)(apart((u8)player.x, head_x[k]) + apart((u8)player.y, head_y[k]));
        if (d < d1) { d2 = d1; hc_from[2] = hc_from[1]; d1 = d; hc_from[1] = k; }
        else if (d < d2) { d2 = d; hc_from[2] = k; }
    }
    hexa_curtain_mouths(HEXA_POSE_ATTACK);
    sfx_play(SFX_ROAR);
}

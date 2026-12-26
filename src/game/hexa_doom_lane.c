#pragma bank 48   /* pinned: hexa_doom.c's bank has no room */
// The Six-fold Breath's lanes (#1586). See hexa_doom.h.
#include <gb/gb.h>

#include "core/types.h"
#include "game/entity.h"
#include "game/hexa_boss.h"
#include "game/hexa_doom.h"
#include "game/player.h"
#include "render/hexa_bg.h"
#include "render/hexa_sanctum_art.h"
#include "render/tiles.h"

static const u8 head_x[HEXA_BG_LIMBS] = HEXA31_LIMB_X;
static const u8 head_y[HEXA_BG_LIMBS] = HEXA31_LIMB_Y;

// The spark of lane t & 7, an eighth of the way further every 8 ticks: from
// the open mouth to the middle of the hero's quarter.
void hexa_doom_lane(u8 t) BANKED {
    u8 l = t & 7, k = (u8)(7 - ((t >> 3) & 7));
    i16 dx = (u8)player.x < 116 ? 62 : 186, dy = (u8)player.y < 116 ? 62 : 186;
    if (l == hexa_spotlight_limb && !hexa_lane_hp) return;   // shut
    if (l < 5 && hexa_limb_state[l] == HEXA_LIMB_BROKEN) return;
    dx -= head_x[l];
    dy -= head_y[l];
    fx_spawn(SPR_FX_IMPACT, 7, (i16)head_x[l] - 4 + (i16)((dx * k) >> 3),
             (i16)head_y[l] - 4 + (i16)((dy * k) >> 3), 14);
}

#pragma bank 41   /* pinned: hexa_doom.c's bank has no room */
// The Six-fold Breath's first tick (#1586). See hexa_doom.h.
#include <gb/gb.h>

#include "audio/sfx.h"
#include "core/types.h"
#include "game/boss_doom.h"
#include "game/entity.h"
#include "game/hexa_boss.h"
#include "game/hexa_doom.h"
#include "game/hexa_heads.h"
#include "game/player.h"
#include "game/room.h"
#include "game/run_state.h"
#include "render/hexa_bg.h"
#include "render/hexa_sanctum_art.h"
#include "render/tiles.h"

static const u8 head_x[HEXA_BG_LIMBS] = HEXA31_LIMB_X;
static const u8 head_y[HEXA_BG_LIMBS] = HEXA31_LIMB_Y;

static u8 apart(u8 a, u8 b) { return a > b ? (u8)(a - b) : (u8)(b - a); }

void hexa_doom_begin(void) BANKED {
    u8 k, d, near = 0, best = 255;
    // The hatchlings go back into their heads: still owed, summoned again.
    for (k = 0; k < HEXA_BROOD_CAP; ++k) {
        u8 s = hexa_brood_slot[k];
        if (s == 0xFF) continue;
        fx_spawn(SPR_FX_IMPACT, 6, entities[s].x, entities[s].y, 12);
        entity_kill(s);
        hexa_brood_slot[k] = 0xFF;
        hexa_brood_unspawned++;
    }
    // The nearest head has the spotlight. Standing, it opens (#1818) and can
    // be felled; out, its lane is shut from the start.
    for (k = 0; k < 5; ++k) {
        d = (u8)((apart((u8)player.x, head_x[k]) >> 1) + (apart((u8)player.y, head_y[k]) >> 1));
        if (d < best) { best = d; near = k; }
        if (hexa_limb_state[k] != HEXA_LIMB_BROKEN) hexa_limb_state[k] = HEXA_LIMB_TELEGRAPH;
    }
    hexa_spotlight_limb = near;
    hexa_bg_calm(HD_X0, HD_Y0, HD_X0 + HD_SIDE - 1, HD_Y0 + HD_SIDE - 1);
    boss_doom_safe(HD_X0, HD_Y0, HD_SIDE, HD_SIDE);
    boss_doom_begin_len(HD_OMEN);
    if (hexa_limb_state[near] == HEXA_LIMB_BROKEN) {
        hexa_lane_hp = 0;
        hexa_doom_shut(near);
    } else {
        hexa_lane_hp = RUN_IS_EASY() ? HD_LANE_EASY_HP : HD_LANE_HP;
        if (hexa_lane_hp > hexa_head_hp[near]) hexa_lane_hp = hexa_head_hp[near];
        hexa_heads_omen(near);
    }
    room_shake(1, 20);
    sfx_play(SFX_ROAR);
}

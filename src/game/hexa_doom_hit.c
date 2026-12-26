#pragma bank 10   /* pinned: hexa_doom.c's bank has no room */
// The Six-fold Breath's answer (#1586): fell the spotlit head and its lane
// shuts. See hexa_doom.h.
#include <gb/gb.h>

#include "audio/sfx.h"
#include "core/types.h"
#include "game/boss_doom.h"
#include "game/hexa_boss.h"
#include "game/hexa_doom.h"
#include "game/room.h"
#include "render/hexa_bg.h"
#include "render/hexa_open.h"
#include "render/hexa_sanctum_art.h"

static const u8 head_x[HEXA_BG_LIMBS] = HEXA31_LIMB_X;
static const u8 head_y[HEXA_BG_LIMBS] = HEXA31_LIMB_Y;

// The calm runs from the loop out past head k: the Doom's first safe
// rectangle (tx, ty, w, h), wider than its own cap.
void hexa_doom_shut(u8 k) BANKED {
    u8 c, *r = SCRATCH_DOOM + 4;
    u8 x0 = HD_X0, y0 = HD_Y0, x1 = HD_X0 + HD_SIDE - 1, y1 = HD_Y0 + HD_SIDE - 1;
    c = (u8)(head_x[k] >> 3);
    if (c < 16) x0 = (u8)(c - 3); else x1 = (u8)(c + 3);
    c = (u8)(head_y[k] >> 3);
    if (c < 16) y0 = (u8)(c - 3); else y1 = (u8)(c + 3);
    r[0] = x0; r[1] = y0;
    r[2] = (u8)(x1 - x0 + 1); r[3] = (u8)(y1 - y0 + 1);
    hexa_bg_calm(x0, y0, x1, y1);
}

void hexa_doom_hit(u8 dmg) BANKED {
    if (hexa_lane_hp > dmg) { hexa_lane_hp -= dmg; return; }
    hexa_lane_hp = 0;
    hexa_doom_shut(hexa_spotlight_limb);
    hexa_open_repaint();         // the wider calm would tint the stone heart
    room_shake(2, 12);
    sfx_play(SFX_WEAK);
}

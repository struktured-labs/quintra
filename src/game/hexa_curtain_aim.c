#pragma bank 43   /* pinned: hexa_curtain.c's bank has no room */
// Where Hexa Dragmar's curtains come from (#1765). See hexa_curtain.h.
#include <gb/gb.h>
#include <string.h>

#include "audio/sfx.h"
#include "core/types.h"
#include "game/bullet_kit.h"
#include "game/entity.h"
#include "game/hexa_curtain.h"
#include "render/hexa_bg.h"
#include "render/hexa_sanctum_art.h"
#include "render/tiles.h"

u8 hc_x, hc_y, hc_a;
u8 hc_from[3];               // by source: [1] the nearest head, [2] the next

static const u8 head_x[HEXA_BG_LIMBS] = HEXA31_LIMB_X;
static const u8 head_y[HEXA_BG_LIMBS] = HEXA31_LIMB_Y;

static void place(u8 src) {
    hc_x = src ? head_x[hc_from[src]] : HEXA31_HEART_X;
    hc_y = src ? head_y[hc_from[src]] : HEXA31_HEART_Y;
}

void hexa_curtain_warn(void) BANKED {
    // Curtains 0 and 2 begin at a head, the rest at the heart.
    place(!(hexa_curtain_n & 0xFDu));
    fx_spawn(SPR_FX_IMPACT, 5, (i16)hc_x - 4, (i16)hc_y - 4, 6);
    if (hexa_curtain_n == 2) {
        place(2);
        fx_spawn(SPR_FX_IMPACT, 5, (i16)hc_x - 4, (i16)hc_y - 4, 6);
    }
    sfx_play(SFX_TICK);
}

void hexa_curtain_aim(u8 src) BANKED {
    place(src);
    hc_a = kit_aim(hc_x, hc_y);
    sfx_play(SFX_HIT);
}

// left, period, t, angle, turn, arms, style
static const kit_stream_t streams[3] = {
    { 18, 8, 1, 0, 3, 2, KIT_DIAMOND | KIT_WEAVE },
    { 24, 6, 1, 0, 3, 2, KIT_DIAMOND | KIT_WEAVE },
    { 28, 5, 1, 0, 5, 2, KIT_STAR },
};

void hexa_curtain_stream(u8 k) BANKED {
    memcpy(&kit_stream, &streams[k], sizeof(kit_stream));
    hexa_curtain_aim(0);
    kit_stream.angle = (u8)(hc_a + 8u);
}

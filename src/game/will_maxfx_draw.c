#pragma bank 68   /* bank 30 (will_maxfx.c) is full */
// MAX Will shares OBJ 32..35 with boss bodies (#1736). Wolfkin also
// draws his dive trail with SPR_FX_SWING, outside the usual 200..203.
// Remember the last tile we copied to each slot so the trail disappears
// on a dark frame or an interrupted dive (#2005).
#include <gb/gb.h>
#include <string.h>

#include "core/types.h"
#include "game/will_corvin.h"
#include "game/will_maxfx.h"
#include "game/will_wolfkin.h"

extern u8 fx_level;
extern i16 fx_px, fx_py;

// All MAX tiles are nonzero. Zero means the slot has been released.
static u8 drew_tile[WILL_MAXFX_OAM_N];

void will_maxfx_draw(void) BANKED {
    will_maxfx_oam_lo = WILL_MAXFX_OAM_LO;
    // Corvin's corona: ticks 41.. of the L4 art (the snap's tick has just
    // been counted). A step past 7 parks its cells.
    if (will_maxfx_live == 3 && fx_level == 4 && will_maxfx_t > 40)
        will_maxfx_oam_lo = will_corona_draw(fx_px, fx_py,
            (u8)(will_maxfx_t - 41));
    if (will_maxfx_live == 1 && fx_level == 4) will_wolfkin_draw_scars();
    {
        u8 k;
        const u8 *src = will_maxfx_oam;
        OAM_item_t *o = &shadow_OAM[WILL_MAXFX_OAM_LO];
        for (k = 0; k < WILL_MAXFX_OAM_N; ++k, src += 4, ++o) {
            if (*src) {
                memcpy(o, src, 4);
                drew_tile[k] = src[2];
            } else {
                if (!(o->prop & 0x08)
                    && ((drew_tile[k] && o->tile == drew_tile[k])
                        || (u8)(o->tile - WILL_MAXFX_TILE) < 4u)) {
                    // The combat tick can end the art while the line cap
                    // has hidden y. Park x too so restore skips it.
                    o->y = 0;
                    o->x = 0;
                }
                drew_tile[k] = 0;
            }
        }
    }
}

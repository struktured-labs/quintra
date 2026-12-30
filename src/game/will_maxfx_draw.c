#pragma bank 68   /* pinned: banks 1-63 are full; bank 30 had 14 bytes left */
// The MAX Will art's OBJ cells, copied into shadow OAM 32..35 (#1357), moved
// from will_maxfx.c (#2005).
//
// The entity pass uses 32..35 as well (a Golem's fists, Hexa's limbs, the
// Cinder Rex), so where no cel is lit only our own last cel is cleared
// (#1736). "Our own" used to mean a tile of the art's four (200..203). But
// Wolfkin's L1 and L2 Sword Dive trails its claw scars in 32 and 33 with
// SPR_FX_SWING (will_wolfkin.c), which is not one of them: when the art
// ended, nothing cleared those cells, and in a room whose entity pass never
// reached 32 the scar stayed on the floor until the next room (#2005, seen on
// an Analogue Pocket; in PyBoy cell 32 still held it ten seconds on). Now the
// cell is ours when it still holds the tile this copy last wrote there, of
// any art, and the old rule stays for cels drawn before this was kept.
//
// A cell is parked with x 0 as well as y 0 (move_sprite(i, 0, 0)'s way). The
// arts end in the combat tick, outside room_draw's guarded build (as #1631's
// pendulum did): a cell the line cap hid in the last build already has y 0
// with its y kept, and oam_cap_restore puts that y back unless x is 0 too
// ("parked since"). With only y cleared, the next build brought the cel back
// and nothing cleared it again (#2005: Sauran's L2 spear under a hit,
// Vespine's L4 cel in a crowd).
#include <gb/gb.h>
#include <string.h>

#include "core/types.h"
#include "game/will_corvin.h"
#include "game/will_maxfx.h"
#include "game/will_wolfkin.h"

extern u8 fx_level;
extern i16 fx_px, fx_py;

static u8 drew;                              // bit k: cell 32 + k is our cel
static u8 drew_tile[WILL_MAXFX_OAM_N];       // the tile we wrote there

void will_maxfx_draw(void) BANKED {
    will_maxfx_oam_lo = WILL_MAXFX_OAM_LO;
    // Corvin's corona: ticks 41.. of the L4 art (the snap's tick has just
    // been counted). A step past 7 parks its cells.
    if (will_maxfx_live == 3 && fx_level == 4 && will_maxfx_t > 40)
        will_maxfx_oam_lo = will_corona_draw(fx_px, fx_py,
            (u8)(will_maxfx_t - 41));
    if (will_maxfx_live == 1 && fx_level == 4) will_wolfkin_draw_scars();
    {
        u8 k, bit = 1;
        const u8 *src = will_maxfx_oam;
        OAM_item_t *o = &shadow_OAM[WILL_MAXFX_OAM_LO];
        for (k = 0; k < WILL_MAXFX_OAM_N; ++k, src += 4, ++o, bit <<= 1) {
            if (*src) {
                memcpy(o, src, 4);
                drew |= bit;
                drew_tile[k] = src[2];
            } else {
                if (!(o->prop & 0x08)
                    && (((drew & bit) && o->tile == drew_tile[k])
                        || (u8)(o->tile - WILL_MAXFX_TILE) < 4u)) {
                    o->y = 0;
                    o->x = 0;
                }
                drew &= (u8)~bit;
            }
        }
    }
}


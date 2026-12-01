#pragma bank 12
#include "render/oam_grid.h"
#include <gb/gb.h>
#include "game/entity.h"
#include "render/reaper_anim.h"

// Square and 24x24 colossi. One banked call replaces 27 or 48 sprite-API
// calls. Crystal, the Sun Golem, and the Void Lord select their bank-1
// poses here, and the Reaper its swayed hem. Stage 8 returns before the
// other tests.
u8 colossus_oam_draw(u8 oam, u8 sx, u8 sy, u8 tile, u8 pal, u8 side,
    const entity_t *e, u8 hide) BANKED {
    OAM_item_t *it = &shadow_OAM[oam];
    u8 c, sway = 0;
    // Bank-1 OBJ 128..143. Hexa owns BG 40..55 and OBJ 88..127,
    // large-boss poses own 64..87, and vertical shots own 208..213.
    if (side == 4 && e->ai_data[2] == 8) {
        if (e->state_timer >= 24 || e->ai_data[7]) {
            pal |= 0x08;
            tile = 128;
        }
    } else if (side == 4 && e->ai_data[2] == 0
        && ((e->ai_data[3] & 0x40) || e->x_pad
            || (e->vx > 0 && e->vx <= 18)
            || (entity_anim_counter & 16))) {
        pal |= 0x08;
        tile = 128;
    } else if (side == 4 && e->ai_data[2] == 6 && (entity_anim_counter & 16)) {
        pal |= 0x08;
        tile = 128;
    } else if (side == 4 && e->ai_data[2] == 5
        && reaper_loaded < REAPER_POSE_FOLD) {
        // A standing Reaper is never a still picture: it hovers one pixel
        // on a 64-frame beat and its hem sways on a 32-frame one.
        if (entity_anim_counter & 32) sy--;
        sway = entity_anim_counter & 16;
    }
    if (!side) return oam;
    // Batched grid write (render/oam_grid.c); a hidden body parks every
    // cell at 0,0 exactly as the old per-cell loop did.
    og_ptr = (u8 *)it;
    og_w = og_h = side; og_tile = tile; og_prop = pal;
    if (hide) { og_y = og_x = og_dx = og_dy = 0; }
    else { og_y = sy; og_x = sx; og_dx = og_dy = 8; }
    oam_grid();
    if (sway && !hide) {
        // Bottom row from the swayed hem in bank-1 OBJ 128..131.
        pal |= 0x08;
        for (c = 0; c != 4; ++c) {
            it[12 + c].tile = (u8)(128 + c);
            it[12 + c].prop = pal;
        }
    }
    return (u8)(oam + (u8)(side * side));
}

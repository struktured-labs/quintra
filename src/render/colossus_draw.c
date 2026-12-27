#pragma bank 36
#include "render/oam_grid.h"
#include <gb/gb.h>
#include "game/boss_flash.h"
#include "game/entity.h"
#include "render/dusk_draw.h"

// Square and 24x24 colossi; the 32x40 Duskharrow is dusk_draw.c's. One banked
// call replaces 27 or 48 sprite-API calls. Crystal, the Sun Golem, and the Void Lord select their bank-1
// poses here, and the standing Void Lord its
// hover, breath, tendril ripple and blink (#321). Stage 8 returns before the
// other tests.
u8 colossus_oam_draw(u8 oam, u8 sx, u8 sy, u8 tile, u8 pal, u8 side,
    const entity_t *e, u8 hide) BANKED {
    OAM_item_t *it = &shadow_OAM[oam];
    u8 c, void_idle = 0, rows = side;
    // Bank-1 OBJ 128..143. Hexa owns BG 40..55 and OBJ 88..127,
    // large-boss poses own 64..87, and vertical shots own 208..213.
    if (side == 4 && e->ai_data[2] == 8) {
        if (e->state_timer >= 24 || e->ai_data[7]) {
            pal |= 0x08;
            tile = 128;
            // Collapsed before a warp: the last 8 ticks shudder (#321).
            if (e->state_timer >= 28)
                sx = (u8)(sx + ((entity_anim_counter & 2) ? 1 : 0xFF));
        } else {
            // Standing Void Lord (#321): never a still picture. It hovers
            // 0-1-2-1 px on a 64-frame beat; the rest is applied after the
            // grid write.
            static const u8 hover[4] = { 0, 1, 2, 1 };
            void_idle = 1;
            sy = (u8)(sy - hover[(entity_anim_counter >> 4) & 3]);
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
    } else if (side == 4 && e->ai_data[2] == 5) {
        return dusk_oam_draw(oam, sx, sy, pal, hide);   // the tall Duskharrow
    }
    if (!side) return oam;
    // Batched grid write (render/oam_grid.c); a hidden body parks every
    // cell at 0,0 exactly as the old per-cell loop did.
    og_ptr = (u8 *)it;
    og_w = side; og_h = rows; og_tile = tile; og_prop = pal;
    // ai_data[7]'s blink is a tell's; a hit flashes white in place (#1738).
    if (boss_flash_t) hide = 0;
    if (hide) { og_y = og_x = og_dx = og_dy = 0; }
    else { og_y = sy; og_x = sx; og_dx = og_dy = 8; }
    oam_grid();
    if (void_idle && !hide) {
        u8 a = entity_anim_counter, spread;
        // Arrival: for 8 ticks after a warp the body assembles out of the
        // void, its outer rows and columns closing in from 4 px apart.
        // Standing, the outer columns breathe 1 px on a 16-frame beat.
        if (e->state_timer < 8) {
            spread = (u8)((8 - e->state_timer) >> 1);
            for (c = 0; c != 4; ++c) {
                it[c].y = (u8)(it[c].y - spread);
                it[12 + c].y = (u8)(it[12 + c].y + spread);
            }
        } else spread = (a & 16) ? 1 : 0;
        if (spread)
            for (c = 0; c != 16; c += 4) {
                it[c].x = (u8)(it[c].x - spread);
                it[c + 3].x = (u8)(it[c + 3].x + spread);
            }
        // Tendrils: the bottom row ripples, neighbours out of step.
        for (c = 0; c != 4; ++c)
            if ((c ^ (a >> 3)) & 1) it[12 + c].y++;
        // Eyes: the eye row closes into the blink pose (bank-1 OBJ 132..135)
        // for 4 frames of every 64.
        if ((a & 63) >= 60)
            for (c = 0; c != 4; ++c) {
                it[4 + c].tile = (u8)(132 + c);
                it[4 + c].prop = (u8)(pal | 0x08);
            }
    }
    return (u8)(oam + (u8)(side * rows));
}

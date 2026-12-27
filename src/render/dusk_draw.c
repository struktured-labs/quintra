#pragma bank 62   /* pinned: bank 36, its caller's, is full */
// The tall Duskharrow (#1306), 32x40 in bank-1 OBJ 40..59 (reaper_gen.c). His
// head stays over the hitbox and his robe hangs 8 px below the old 32x32 body.
//
// The fight runs out of the 40 OBJ, and a bullet without one still hits
// (#1883), so he takes only cells that show something: none on a frame he is
// blinked out, and in the fold and the wisp the two middle columns. The outer
// ones are blank tiles, and cost 10 of his 20. Standing, he skips `skip`.
#include <gb/gb.h>
#include "game/boss_flash.h"
#include "game/entity.h"
#include "render/dusk_draw.h"
#include "render/oam_grid.h"
#include "render/reaper_anim.h"

#define DUSK_TILE 40u
#define SWAY_TILE 128u          // the swayed hem, bank-1 OBJ 128..131

// The cells each standing pose (REST, RAISE, LINK, CAST) goes without: the
// blank top left one, and those with 8 or fewer pixels, all outline.
// test_reaper_animation.py checks them against the art.
static const u8 skip[4][5] = {
    { 0, 4, 8, 255 }, { 0, 3, 4, 8, 255 }, { 0, 3, 4, 255 }, { 0, 3, 255 },
};

u8 dusk_oam_draw(u8 oam, u8 sx, u8 sy, u8 pal, u8 hide) BANKED {
    OAM_item_t *it = &shadow_OAM[oam];
    u8 c, cells;
    u8 narrow = reaper_loaded >= REAPER_POSE_FOLD;
    // ai_data[7]'s blink is a tell's; a hit flashes white in place (#1738).
    if (hide && !boss_flash_t) return oam;
    og_ptr = (u8 *)it;
    og_w = narrow ? 2 : 4;
    // When all five rows do not fit under the cap, the top four still draw.
    og_h = (u8)(oam + 20) <= entity_oam_cap ? 5 : 4;
    cells = (u8)(og_w * og_h);
    og_tile = DUSK_TILE;
    og_prop = (u8)(pal | 0x08);
    og_x = narrow ? (u8)(sx + 8) : sx;
    og_y = sy;
    og_dx = og_dy = 8;
    // A standing Reaper is never a still picture: it hovers one pixel on a
    // 64-frame beat and its hem sways on a 32-frame one.
    if (!narrow && (entity_anim_counter & 32)) og_y--;
    oam_grid();
    if (narrow) {
        for (c = 0; c != cells; ++c)
            it[c].tile = (u8)(DUSK_TILE + 1 + ((c >> 1) << 2) + (c & 1));
    } else if (cells == 20 && (entity_anim_counter & 16)) {
        for (c = 0; c != 4; ++c) it[16 + c].tile = (u8)(SWAY_TILE + c);
    }
    if (!narrow) {
        // The last cells take the skipped ones' places.
        const u8 *s = skip[reaper_loaded];
        do {
            --cells;
            it[*s] = it[cells];
            it[cells].y = 0;            // or its copy stays on when nothing follows
        } while (*++s != 255);
    }
    return (u8)(oam + cells);
}

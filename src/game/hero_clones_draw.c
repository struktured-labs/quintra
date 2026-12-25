#pragma bank 32
// Hero Clones (#1743): drawing (see hero_clones.h).
#include <gb/gb.h>
#include "core/types.h"
#include "game/entity.h"
#include "game/enemy_new_ai.h"
#include "game/enemy_new_draw.h"
#include "game/hero_clones.h"
#include "game/hero_dir.h"
#include "game/magic.h"
#include "game/oam_cap.h"
#include "game/picsean_vortex.h"
#include "game/player.h"
#include "game/powerup.h"
#include "game/room.h"
#include "render/tiles.h"

extern u8 entity_oam_high;

// The room's ghostly OBJ palettes, never the hero's slot 1: cold blue, or
// bone white for the dark or blue heroes blue would not tell apart.
static u8 clone_pal(void) {
    return (player.class_id == 2 || player.class_id == 3) ? 0 : 3;
}

// Each clone shows on every other build, which reads as see-through and
// halves the cost. They take the cells the entity pass left free and are
// tagged OAM_CAP_LOW, so a full table or a crowded line loses clones first,
// never a monster or a shot. Raising entity_oam_high (as the Glare Sentry
// does) lets the next entity pass park the cells.
void hero_clones_draw(void) BANKED {
    static const u8 face_of[8] = { FACE_N, FACE_E, FACE_E, FACE_E,
        FACE_S, FACE_W, FACE_W, FACE_W };
    u8 *it;
    u8 i, k, oam = entity_oam_high, top = entity_oam_cap;
    u8 face = player.facing;
    u8 pal = (u8)(clone_pal() | OAM_CAP_LOW);
    if (hero_clones_room != magic_room_serial) return;
    // The last three seconds: they fade in and out.
    if (powerup_ticks <= 22 && (hero_clones_clock & 8)) return;
    if (nm_xo_hi > oam) oam = nm_xo_hi;      // the new monsters' extras
    if (top > 35) top = 35;                  // 35..39: fixed overlay cells
    if (picsean_vortex_ticks) top = PICSEAN_VORTEX_OAM_LO;
    it = (u8 *)&shadow_OAM[oam];
    for (k = (u8)(entity_anim_counter & 1); k < hero_clones_n; k += 2) {
        u8 sx, sx8, sy, t, flip, prop;
        u16 pose;
        if ((u8)(oam + 4) > top) break;
        // From either end in turn, so a shortfall is shared.
        i = k;
        if (entity_anim_counter & 2) {
            u8 p = (u8)(k & 1), last = (u8)(hero_clones_n - 1);
            i = (u8)(last - ((last ^ p) & 1) - k + p);
        }
        sx = (u8)(hero_clones_x[i] - room_camera_x + 8);
        sy = (u8)(hero_clones_y[i] - room_camera_y + 16);
        // Off the view, or over the HUD row: not drawn.
        if ((u8)(sx + 8) >= 176 || (u8)(sy - 1) >= 136) continue;
        player.facing = face_of[hero_clones_dir[i]];
        pose = hero_pose(((u8)(hero_clones_clock + (i << 2)) & 8)
            ? SPR_CLASS_WALK_B_BASE : SPR_CLASS_WALK_A_BASE);
        t = HERO_POSE_TILE(pose);
        flip = HERO_POSE_FLIP(pose);        // columns swapped: tiles are even
        prop = flip ? (u8)(pal | S_FLIPX) : pal;
        sx8 = (u8)(sx + 8);
        *it++ = sy; *it++ = sx;  *it++ = (u8)(t ^ flip); *it++ = prop; ++t;
        *it++ = sy; *it++ = sx8; *it++ = (u8)(t ^ flip); *it++ = prop; ++t;
        sy += 8;
        *it++ = sy; *it++ = sx;  *it++ = (u8)(t ^ flip); *it++ = prop; ++t;
        *it++ = sy; *it++ = sx8; *it++ = (u8)(t ^ flip); *it++ = prop;
        oam += 4;
    }
    player.facing = face;
    if (oam > entity_oam_high) entity_oam_high = oam;
}

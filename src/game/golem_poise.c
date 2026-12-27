#pragma bank 60   /* pinned: golem_fists.c's bank has no room */
// Small ones of the fists' (#1742): how many are off their rest, the tremble
// as a Judgment closes, and where a slam aims (#1879).
#include <gb/gb.h>

#include "core/types.h"
#include "game/golem_fuse.h"
#include "game/golem_huge.h"
#include "game/player.h"
#include "game/room.h"
#include "game/sun_golem.h"

static u8 *fist_at(u8 i) {
    u8 *f = i < 2 ? SCRATCH_GOLEM : sun_state + SS_FIST2;
    return (i & 1) ? f + GH_FIST_BYTES : f;
}

// Two of golem_fists.c's, here for the room.
u8 golem_fists_moving(void) BANKED {
    u8 k, n = 0;
    for (k = 0; k < sg_fists; ++k)
        if ((fist_at(k)[GH_FS] & 0x7F) != GH_REST) ++n;
    return n;
}

void golem_fists_tremble(u8 low) BANKED {
    u8 k;
    for (k = 0; k < sg_fists; ++k)
        fist_at(k)[GH_FH] = (u8)((k < 2 ? SG_FIST_RISE : SG_FIST_RISE_2) - low);
}

static u8 toward(u8 v, u8 target, u8 s) {
    if (v < target) return (u8)(target - v <= s ? target : v + s);
    if (v > target) return (u8)(v - target <= s ? target : v - s);
    return v;
}

#define BODY_W    ((u8)(GH_W * 8))
#define FOOT_ROW  ((u8)((GH_Y0 + GH_H - 1) * 8))   // the lowest row over the body

// The fist follows the hero, 3 px a tick. #1879: up beside the body too. It
// used to stop at his feet's row, and a hero above that fought him in peace.
// Never onto the body: there it keeps to his feet's row, as before.
void golem_fist_aim(u8 *f) BANKED {
    u8 left = (u8)(gh_box_x << 3), right = (u8)(left + BODY_W);
    u8 x = (u8)player.x, y = (u8)player.y;
    u8 edge = (u8)(room_world_width - 24), low = (u8)(room_world_height - 24);
    if (f[GH_FT] <= SG_FIST_TELL) {
        // Holding still. In front of the gold wall it trembles, or it is lost
        // on it; the last tick is back on its height.
        y = f[GH_FY];
        if (y < GH_RISE + 8)
            f[GH_FH] = (u8)((y < GH_RISE ? y : GH_RISE) - ((f[GH_FT] >> 1) & 1));
        return;
    }
    if (GH_HERO_BESIDE()) {
        if (x < left) { if (x > (u8)(left - 16)) x = (u8)(left - 16); }
        else if (x < right) x = right;
    }
    if (x < 8) x = 8;
    if (x > edge) x = edge;
    f[GH_FX] = x = toward(f[GH_FX], x, 3);
    if ((u8)(x + 16) > left && x < right && y < FOOT_ROW) y = FOOT_ROW;
    if (y < 8) y = 8;
    if (y > low) y = low;
    f[GH_FY] = y = toward(f[GH_FY], y, 3);
    // Lower under the ceiling: a tell off screen is no tell.
    f[GH_FH] = y < GH_RISE ? y : GH_RISE;
}

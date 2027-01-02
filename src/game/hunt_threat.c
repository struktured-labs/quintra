#pragma bank 76
// #2070: the trap hunt's dasher (variant 2, stages 3, 6 and 9) gets the Stage
// Reaper's threat in its own shape. The dash is the strike: touching the body
// while it dashes takes the scythe's rule (reaper_mortal_apply: at most half
// max HP, floor one heart, lethal at one heart on Normal, never on Easy).
// The lane follows the hero through the tell and locks DASH_LOCK frames
// before the dash (marked along its length throughout), so a sidestep on the
// lock beats it.

#include <gb/gb.h>

#include "audio/sfx.h"
#include "core/types.h"
#include "game/enemy_ai.h"
#include "game/entity.h"
#include "game/hunt_threat.h"
#include "game/player.h"
#include "game/reaper_cast.h"
#include "render/tiles.h"

// The dash's lane: one of eight, at the hero, as the Reaper picks its scythe's lane (a diagonal unless one axis is
// over twice the other). The old lane was cardinal, horizontal unless the
// hero stood 32 px off it, so a hero at an angle was never in it.
u8 hunt_dash_aim(entity_t *e) BANKED {
    i16 dx = (i16)player.x - FIX8_TO_INT(e->x);
    i16 dy = (i16)player.y - FIX8_TO_INT(e->y);
    i16 ax = dx < 0 ? -dx : dx, ay = dy < 0 ? -dy : dy;
    if (ax > (i16)(ay << 1)) return dx >= 0 ? 2 : 6;
    if (ay > (i16)(ax << 1)) return dy >= 0 ? 4 : 0;
    if (dx >= 0) return dy >= 0 ? 3 : 1;
    return dy >= 0 ? 5 : 7;
}

// Through the tell the lane follows the hero, as the Reaper aims its scythe
// at release; DASH_LOCK frames before the dash it locks, with a click and
// faster glints, so a hero who sees the locked lane can step off it. Three
// glints mark the lane 16, 32 and 48 px out (the dash covers 48).
#define DASH_LOCK 14

void hunt_dash_tell(entity_t *e) BANKED {
    u8 t = e->ai_data[3], d, k;
    i16 x = FIX8_TO_INT(e->x) + 4, y = FIX8_TO_INT(e->y) + 4;
    if (t > DASH_LOCK) e->ai_data[4] = hunt_dash_aim(e);
    else if (t == DASH_LOCK) sfx_play(SFX_TICK);
    if (t > DASH_LOCK ? (t & 7) : (t & 3)) return;
    d = e->ai_data[4];
    for (k = 1; k <= 3; ++k)
        fx_spawn(SPR_FX_MORTAL_SCYTHE, 4,
            x + (i16)dir8_dx[d] * (i16)(k << 4),
            y + (i16)dir8_dy[d] * (i16)(k << 4), t > DASH_LOCK ? 5 : 2);
}

// Each dash frame: the body itself is the scythe. I-frames and a Sauran
// guard spend it first, as they spend the scythe.
void hunt_dash_strike(entity_t *e) BANKED {
    if (player.hp && !player.iframes && !player.shield_timer
        && aabb_overlap_player(e))
        reaper_mortal_apply();
}

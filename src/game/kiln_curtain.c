#pragma bank 62   /* lane 2's bank in bank-map.txt */
// The Kiln King's curtains (#1766). See kiln_curtain.h.
#include <gb/gb.h>
#include <string.h>

#include "game/boss_phase.h"
#include "game/bullet_kit.h"
#include "game/kiln.h"
#include "game/kiln_curtain.h"
#include "game/player.h"
#include "game/run_state.h"

// A chimney's stream, Normal and Easy: kit_stream's seven bytes, `angle`
// counted from the hero's. Act II unrolls a ring of stars from one edge of a
// gap beside the hero round to the other; Act III weaves a double helix.
static const u8 smoke[4][7] = {
    { 13,  2, 1,  8, 2, 1, KIT_STAR }, { 11,  2, 1, 10, 2, 1, KIT_STAR },
    { 12,  8, 1,  8, 3, 2, KIT_DIAMOND | KIT_WEAVE },
    {  8, 12, 1,  8, 3, 2, KIT_DIAMOND | KIT_WEAVE }
};
static u8 pipe;                      // the chimney the stream leaves

static u8 pipe_x(u8 c) { return (u8)((kiln_tx << 3) + 16 + (c << 4)); }

void kiln_curtain_tick(void) BANKED {
    if (!kit_stream.left) return;
    if (kiln_mode == KM_DOOM || kiln_chim[pipe] != KC_SMOKE) kit_stream.left = 0;
    else kit_stream_tick(pipe_x(pipe), (u8)((kiln_ty << 3) + 4));
}

void kiln_smoke_volley(u8 c) BANKED {
    u8 n = RUN_IS_EASY() ? 1 : 0, x = pipe_x(c), y = (u8)((kiln_ty << 3) + 4);
    if (!kit_ready()) return;
    kit_damage = 1;
    pipe = c;
    if (boss_act >= 2) n += 2;
    memcpy(&kit_stream, smoke[n], sizeof(kit_stream));
    if (c & 1) {                         // the other way round
        kit_stream.angle = (u8)-kit_stream.angle;
        kit_stream.turn = 0xFE;
    }
    kit_stream.angle += kit_aim(x, y);
}

void kiln_spit(u8 x, u8 y, u8 what) BANKED {
    u8 a, n;
    if (!kit_ready()) return;
    kit_damage = 1;
    a = kit_aim(x, y);
    if (what == SPIT_SEAM) {               // open on one side of the hero
        kit_ring(x, y, (u8)(a + 4), 2, 16, KIT_BLADE | KIT_PETAL);
        return;
    }
    // Never point-blank: a hero under the kiln got the orb from 10 px.
    if ((u8)(player.x + 40 - x) < 64 && (u8)(player.y + 44 - y) < 64) return;
    if (what == SPIT_ORB) { kit_shot(x, y, a, KIT_ORB); return; }
    // A fan: an even count leaves the hero on a gap.
    n = 3;
    if (RUN_IS_EASY()) { n = 4; what -= 2; }
    kit_ring(x, y, a, n, what, KIT_SHARD);
}

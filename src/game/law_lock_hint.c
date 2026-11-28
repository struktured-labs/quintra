#pragma bank 24
// Law Lock readability (#271, #266). Pinned to a roomy bank (24): law_lock.c's
// bank 18 sits just above the layout floor.

#include <gb/gb.h>
#include <gb/cgb.h>

#include "audio/sfx.h"
#include "core/types.h"
#include "game/law_lock.h"
#include "game/player.h"
#include "game/room.h"
#include "game/run_state.h"
#include "render/hud.h"
#include "render/tiles.h"

// Current room's far door column and row (law_lock.c).
extern u8 law_lock_east;
extern u8 law_lock_south;

static u8 bump_cool;

// A closed Law gate is a solid pillar pair in a doorway. Pushing into one
// used to do nothing at all, so it read as a broken or mysterious door.
// Name it: the HUD says LAW, the same word the Compass key uses, with the
// "can't" sound. Called only while this room has a closed gate and a
// direction is held.
void law_lock_bump(u8 keys) BANKED {
    static const u8 key_for[4] = { J_UP, J_RIGHT, J_DOWN, J_LEFT };
    u8 tx, ty, d;
    if (bump_cool) { bump_cool--; return; }
    tx = (u8)((player.x + 8) >> 3);
    ty = (u8)((player.y + 12) >> 3);
    for (d = 0; d < 4; ++d) {
        u8 gx, gy, dx, dy;
        if (!((law_lock_closed_dirs >> d) & 1) || !(keys & key_for[d]))
            continue;
        // Doorway centre, as law_lock_apply_room places the pillars.
        gx = (d == DIR_E) ? law_lock_east : (d == DIR_W) ? 0 : 9;
        gy = (d == DIR_N) ? 0 : (d == DIR_S) ? law_lock_south : 8;
        dx = (tx > gx) ? (u8)(tx - gx) : (u8)(gx - tx);
        dy = (ty > gy) ? (u8)(ty - gy) : (u8)(gy - ty);
        // Within two tiles of the pillar pair, along either axis.
        if (dx > 2 || dy > 2) continue;
        bump_cool = 120;
        hud_show_word(NW_LAW);
        sfx_play(SFX_REFUSE);
        return;
    }
}

static void key_put(u8 x, u8 tile, u8 attr) {
    VBK_REG = 0; set_bkg_tiles(x, 16, 1, 1, &tile);
    VBK_REG = 1; set_bkg_tiles(x, 16, 1, 1, &attr);
    VBK_REG = 0;
}

// Compass key: a corridor swatch and "LAW", both in the colour of the
// active Law state. Corridors of that colour are open now; the others wait
// for an altar. It appears only once something on the map wears a Law
// colour (a gated corridor with both rooms known, or a charted altar):
// before that the bare word had nothing to refer to.
void law_lock_map_key(void) BANKED {
    u8 g, shown = 0;
    u8 attr = (run_state.dungeon_law & DUNGEON_LAW_STATE_BIT)
        ? BGPAL_CRACK : BGPAL_DOOR;
    for (g = 0; g < ll_gate_n; ++g)
        if (run_state_dungeon_cell_seen(ll_gate_a[g])
            && run_state_dungeon_cell_seen(ll_gate_b[g])) shown = 1;
    for (g = 0; g < ll_altar_n; ++g)
        if (run_state_dungeon_cell_seen(ll_altar[g])) shown = 1;
    if (!shown) return;
    key_put(15, BGT_MAP_PATH_H, attr);
    key_put(16, BGT_AREA_L, attr);
    key_put(17, BGT_AREA_A, attr);
    key_put(18, BGT_AREA_W, attr);
}

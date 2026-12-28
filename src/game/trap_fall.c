#pragma bank 72   /* the 2 MiB cartridge's upper half; bank 45 is full */
// Falling into a pit (trap_hazards.h): the teeter at the lip (#1929), the
// fall, and the climb back out.
#include <gb/gb.h>
#include "audio/sfx.h"
#include "core/types.h"
#include "game/pickup.h"
#include "game/player.h"
#include "game/room.h"
#include "game/run_state.h"
#include "game/trap_hazards.h"
#include "game/trap_holes.h"
#include "game/waygear.h"
#include "render/hud.h"
#include "render/tiles.h"

static u8 pit_under(ppos_t x, ppos_t y) {
    return room_tile_at_px(x + 8, y + 12) == BGT_PIT;
}

static void climb_out(u8 grace) {
    if (!pit_under(trap_safe_x, trap_safe_y)
        && room_player_position_clear(trap_safe_x, trap_safe_y)) {
        player.x = trap_safe_x;
        player.y = trap_safe_y;
    } else {
        trap_holes_stumble_off();
        trap_safe_x = player.x;
        trap_safe_y = player.y;
    }
    if (player.iframes < grace) player.iframes = grace;
    // A held direction would walk straight back in; for a moment the lip
    // just pushes the hero back to solid ground.
    TRAP_S->fall_grace = 60;
}

static u8 trap_pit_fall(void) {
    room_shake(2, 14);
    sfx_play(SFX_HURT);
    // Easy keeps falls recoverable while a heart remains, like its collapsing
    // floor: one heart, back to the last solid footing.
    if (RUN_IS_EASY() && player.hp > 2) {
        player.hp = (u8)(player.hp - 2);
        hud_redraw_hp();
        climb_out(60);
        return 0;
    }
    player.hp = 0;
    if (pickup_try_phoenix_revive()) {
        // The revive restores half the hearts and 120 i-frames; the hero
        // wakes on the last solid ground instead of at the bottom.
        climb_out(120);
        return 0;
    }
    return 1;
}

// The hero's feet are over a pit this tick. 1: they fell to their death.
u8 trap_pit_step(void) BANKED {
    u8 g = TRAP_S->fall_grace;
    if (TRAP_HERO_CROSSES_PITS()) return 0;
    if (!g) g = TRAP_TEETER;
    if (g & TRAP_TEETER) {
        // #1929: the lip holds a moment before the fall, so brushing a
        // pit is not death. It fills three times as fast as it drains
        // (trap_room_tick): a slow hero is not over the edge on every tick.
        if (g >= (u8)(TRAP_TEETER + 3u * TRAP_TEETER_TICKS)) {
            TRAP_S->fall_grace = 0;
            return trap_pit_fall();
        }
        if ((g & 15) < 3) sfx_play(SFX_TICK);     // every fifth tick or so
        // One more than that drain takes.
        TRAP_S->fall_grace = (u8)(g + 4u);
    }
    // Only from right beside the lip: ground that opened underfoot (a
    // crumble cell) leaves the hero where they stand, to step off.
    if ((u8)((u8)(player.x - trap_safe_x) + 8u) <= 16u
        && (u8)((u8)(player.y - trap_safe_y) + 8u) <= 16u) {
        player.x = trap_safe_x;
        player.y = trap_safe_y;
    }
    return 0;
}

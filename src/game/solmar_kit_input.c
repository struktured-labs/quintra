#pragma bank 11
// Keys for Solmar's KIT page (#1767, solmar_kit.c), and his magic swap.

#include <gb/gb.h>

#include "audio/sfx.h"
#include "core/types.h"
#include "game/player.h"
#include "game/solmar.h"

static void swap_magic(u8 back) {
    u8 to = PLAYER_MAGIC_CLASS;
    if (back) to = to ? (u8)(to - 1) : 4;
    else to = to >= 4 ? 0 : (u8)(to + 1);
    player.solmar = (u8)((player.solmar & 0xF8u) | to);
    // A B tool stays in hand; his power changes with the hero.
    if (player.active_item < 15u) player.active_item = (u8)(10u + to);
}

// 0 stay, 1 resume the room, 2 the next Pack page (inventory_aim_tick's).
u8 solmar_kit_tick(u8 pressed) BANKED {
    if (pressed & (J_START | J_B | J_SELECT)) {
        solmar_kit_open = 0;
        return (pressed & J_SELECT) ? 2 : 1;
    }
    if (pressed & (J_UP | J_DOWN)) solmar_kit_row ^= 1;
    else if (pressed & (J_LEFT | J_RIGHT)) {
        if (solmar_kit_row) swap_magic(pressed & J_LEFT);
        else if (!solmar_swap(pressed & J_LEFT)) {
            sfx_play(SFX_REFUSE);
            return 0;
        }
    } else return 0;
    sfx_play_cue(SFX_CUE_CURSOR);
    solmar_kit_draw();
    return 0;
}

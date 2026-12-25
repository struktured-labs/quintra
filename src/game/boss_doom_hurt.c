#pragma bank 56   /* pinned: boss_doom.c's bank has no room */
// What a Doom Strike does to a hero outside the safe cells (#1577). See
// boss_doom.h, "The hit".
#include <gb/gb.h>

#include "audio/sfx.h"
#include "core/types.h"
#include "game/boss_doom.h"
#include "game/combat.h"
#include "game/player.h"
#include "game/room.h"
#include "game/run_state.h"
#include "render/hud.h"

#define EASY RUN_IS_EASY()

void boss_doom_hurt(void) BANKED {
    // A dodge-dash in flight carries the hero through the strike.
    u8 hp = player.hp;
    if (room_dash_timer) { sfx_play(SFX_WEAK); return; }
    if (player.shield_timer) {
        // A ward takes the edge off: an ordinary 2, and the ward breaks.
        player.shield_timer = 0;
        hp = hp > 2 ? (u8)(hp - 2) : 0;
    } else {
        hp = hp > 2 ? 2 : 0;           // one heart; on one heart, the fall
    }
    // Easy never kills: a hero on one heart or less keeps what they had.
    if (EASY && !hp) hp = player.hp > 2 ? 2 : player.hp;
    player.hp = hp;                    // 0: room.c gives Phoenix its chance
    player.iframes = 60;
    g_hitstop = 6;
    hud_redraw_hp();
    sfx_play(SFX_HURT);
}

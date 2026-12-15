#pragma bank 41   // #1293: moved from bank 14 (under its floor)

#include <gb/gb.h>

#include "core/types.h"
#include "game/inventory_copy.h"
#include "render/text.h"
#include "game/claw_forms.h"
#include "game/player.h"

void inventory_write_weapon_tip(u8 index) BANKED {
    static const char *const tips[7] = {
        "STAB SLASH MAX", "HEAVY HIT MAX", "RETURNING MAX",
        "PIERCE BUBBLE MAX", "FAST CRIT MAX", "SLOW SWEEP MAX",
        "LONG STAB MAX",
    };
    // The Claw Sword names its form (#210), with what the form adds.
    static const char *const claw_tips[4] = {
        "FANGCLAW STAB MAX", "RENDCLAW BLEEDS", "SHARDCLAW CRACKS",
        "REAPCLAW DRAGS IN",
    };
    if (index == 0) {
        text_write(claw_tips[CLAW_FORM()]);
        return;
    }
    if (index < 5) {
        text_write(tips[index]);
        return;
    }
    // Generated item slots 20/21 are the two run-found melee weapons.
    if (index >= 20 && index <= 21) {
        text_write(tips[index - 15]);
        return;
    }
    text_write("PRIMARY ATTACK");
}

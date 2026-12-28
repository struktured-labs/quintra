#pragma bank 72   /* roomy; sram_write.c's bank 26 is at its floor */
// The paused run is over: its record is void. An attract demo, a Boss Rush and
// Solmar's duel (#1915) are no part of it and leave it alone.
#include <gb/gb.h>

#include "core/types.h"
#include "game/attract.h"
#include "game/boss_rush.h"
#include "game/duel.h"
#include "game/sram.h"

void sram_clear_run(void) BANKED {
    if (attract_demo || rush_active || duel_on) return;
    disable_interrupts();                // as sram_write.c's open and close
    ENABLE_RAM_MBC5;
    SWITCH_RAM_MBC5(0);
    *(volatile u8 *)0xA000 = 0;
    DISABLE_RAM_MBC5;
    enable_interrupts();
}

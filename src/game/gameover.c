#pragma bank 10
// GAMEOVER: death card (death_screen.c), returns to TITLE.

#include <gb/gb.h>
#include <gb/cgb.h>

#include "core/types.h"
#include "game/gameover.h"
#include "game/death_screen.h"

BANKREF(gameover_enter)

// The card itself (frame, big score, hero, lore line) lives in the banked
// death_screen.c; bank 10 keeps only this shim (256 B floor).
void gameover_enter(void) {
    death_screen_enter();
}

void gameover_exit(void) {}

screen_id_t gameover_tick(u8 keys, u8 pressed) {
    return death_screen_tick(keys, pressed);
}

void gameover_draw(void) {}

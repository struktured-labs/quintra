#ifndef QUINTRA_GAME_DEATH_SCREEN_H
#define QUINTRA_GAME_DEATH_SCREEN_H

// Death presentation (design: lane 14 death-screen plan). SCREEN_GAMEOVER
// stays the screen id; gameover.c (bank 10) is a thin shim over these.

#include <gb/gb.h>
#include "core/types.h"
#include "game/screen.h"

// Set by room_start_death() the moment the hero falls, before the 50-frame
// beat: the suspend save is already cleared and the run already counted, so
// a power-off during the beat or the animation cannot keep or uncount it.
extern u8 death_flags;         // DEATH_RECORDED | screen-private bits
#define DEATH_RECORDED 0x01    // this death's meta record is written
// Stage of the Colossus that killed, 0xFF none. Stored as stage + 1 in the
// high nibble of death_flags (#572: one WRAM byte instead of two).
#define death_boss_stage ((u8)((death_flags >> 4) - 1))

// Clear the run, record the meta result, snapshot the boss context. Called
// from room_start_death(); idempotent per death.
void death_record_now(void) BANKED;

void        death_screen_enter(void) BANKED;
screen_id_t death_screen_tick(u8 keys, u8 pressed) BANKED;

#endif

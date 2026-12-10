// BOSS RUSH — the nine Colossi in campaign order, then Hexa Dragmar, with a
// seeded random hero + kit and a 3-card draft between fights. One life.
// Uses the SCREEN_BOSS slot for its reveal / intermission / results pages.
#ifndef QUINTRA_GAME_BOSS_RUSH_H
#define QUINTRA_GAME_BOSS_RUSH_H

#include <gb/gb.h>

#include "core/types.h"
#include "game/screen.h"

#define RUSH_BOSSES 10u          // 9 Colossi + Hexa Dragmar
#define RUSH_PAGE_REVEAL 0u
#define RUSH_PAGE_INTERMISSION 1u
#define RUSH_PAGE_RESULTS 2u
#define RUSH_POST_KILL_FRAMES 180u

// Nonzero for the whole rush run. Suppresses suspend saves and redirects the
// boss-kill / death / victory exits of ROOM to the rush pages.
extern u8 rush_active;
// Post-kill countdown owned by ROOM: when it reaches zero ROOM switches to
// SCREEN_BOSS (intermission or results).
extern u8 rush_wait;

screen_id_t rush_start_from_title(void) BANKED;
void rush_on_run_init(void) BANKED;
void rush_on_boss_down(void) BANKED;
screen_id_t rush_on_death(void) BANKED;

// Records > RIGHT: the best rush so far (cart SRAM bank 2, checksummed),
// drawn onto the title's text field (title page 4).
void rush_records_render(void) BANKED;

// Screen hooks: the loop maps BANK(rush_enter) before calling these.
void        rush_enter(void);
void        rush_exit(void);
screen_id_t rush_tick(u8 keys, u8 pressed);
void        rush_draw(void);

BANKREF_EXTERN(rush_enter)

#endif

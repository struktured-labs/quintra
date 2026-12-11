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

// One WRAM byte (#572: WRAM sits at the stack floor). 0 = no rush;
// otherwise a rush is running and rush_state - 1 is the post-kill countdown
// owned by ROOM: when it reaches zero ROOM switches to SCREEN_BOSS
// (intermission or results). RUSH_POST_KILL_FRAMES + 1 must fit a u8.
extern u8 rush_state;
#define RUSH_OFF  0u
#define RUSH_LIVE 1u   // running, no countdown pending
// Nonzero for the whole rush run. Suppresses suspend saves and redirects the
// boss-kill / death / victory exits of ROOM to the rush pages.
#define rush_active (rush_state != RUSH_OFF)
#if RUSH_POST_KILL_FRAMES + RUSH_LIVE > 255
#error "RUSH_POST_KILL_FRAMES no longer fits rush_state"
#endif

screen_id_t rush_start_from_title(void) BANKED;
void rush_on_run_init(void) BANKED;
void rush_on_boss_down(void) BANKED;
screen_id_t rush_on_death(void) BANKED;
// room.c hooks: rush branch or the campaign default (bank 1 is full).
screen_id_t rush_room_death(void) BANKED;
void        rush_room_unseal(void) BANKED;
screen_id_t rush_room_post(void) BANKED;

// Screen hooks: the loop maps BANK(rush_enter) before calling these.
void        rush_enter(void);
void        rush_exit(void);
screen_id_t rush_tick(u8 keys, u8 pressed);
void        rush_draw(void);

BANKREF_EXTERN(rush_enter)

#endif

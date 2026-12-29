// BOSS RUSH — the nine Colossi in campaign order, then Hexa Dragmar, with a
// seeded random hero + kit and a 3-card draft between fights. One life.
// Uses the SCREEN_BOSS slot for its reveal / intermission / results pages.
#ifndef QUINTRA_GAME_BOSS_RUSH_H
#define QUINTRA_GAME_BOSS_RUSH_H

#include <gb/gb.h>

#include "core/types.h"
#include "game/screen.h"

// #1910: the hit floor's bonus in The Unnamer's rush fight (enemy_curve.c).
#ifndef RUSH_UNNAMER_HIT_BONUS
#define RUSH_UNNAMER_HIT_BONUS 1u
#endif
#define RUSH_BOSSES 10u          // 9 Colossi + Hexa Dragmar
#define RUSH_PAGE_REVEAL 0u
#define RUSH_PAGE_INTERMISSION 1u
#define RUSH_PAGE_RESULTS 2u
#define RUSH_PAGE_SOLMAR 3u        // after Hexa, once he is unlocked: NEXT ? ? ? (#1915)
#define RUSH_SOLMAR_LOST 1u
#define RUSH_SOLMAR_WON  2u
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
// The eleventh fight, Solmar, is over (duel.c duel_exit): the results.
screen_id_t rush_after_solmar(u8 won) BANKED;
// #757: the HP a rush fight keeps, from the campaign value. Stages 0..8
// are the Colossi (procgen's boss spawn); 9 is Hexa Dragmar, fight 10
// (hexa_sanctum_enter, #813).
u8 rush_colossus_hp(u8 stage, u8 hp) BANKED;
// A Colossus's spawn HP after the campaign share: Boss Rush's share, or
// the post-win descent's ramp (#1523); else hp unchanged.
u8 colossus_spawn_hp(u8 stage, u8 hp) BANKED;

// Best rush ever, also bank 3, well clear of the live block. A blank or
// corrupt cart reads as "no rush yet" (magic + checksum).
typedef struct {
    u8  magic[2];        // 'R' 'B'
    u8  best_k;          // fights won in the best rush (10 = cleared)
    u8  best_tag;        // class in bits 0..2 and the RUSH_TAG_* bits
    u16 best_time;       // seconds over those best_k fights
    u32 best_seed;
    u16 tries;
    u16 clears;
    u8  sum;
} rush_rec_t;
#define RUSH_TAG_PICKED 0x80u
#define RUSH_TAG_EASY   0x40u
#define RUSH_TAG_REROLL 0x20u
// The Road Echo came with the kit (#1925). Provisional: such a rush ranks as
// any other. No record had this bit before, so an old one reads as without.
#define RUSH_TAG_ECHO   0x10u
#define RUSH_HERO_SOLMAR 5u
// The record (title_records.c draws it: Records > RIGHT).
void rush_rec_load(rush_rec_t *r) BANKED;

// Screen hooks: the loop maps BANK(rush_enter) before calling these.
void        rush_enter(void);
void        rush_exit(void);
screen_id_t rush_tick(u8 keys, u8 pressed);
void        rush_draw(void);

BANKREF_EXTERN(rush_enter)

#endif

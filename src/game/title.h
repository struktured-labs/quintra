#ifndef QUINTRA_GAME_TITLE_H
#define QUINTRA_GAME_TITLE_H


#include <gb/gb.h>
#include "core/types.h"
#include "game/screen.h"

// 0xFF for an ordinary run, otherwise the zero-based destination selected
// through the hidden title-screen Rift Index. RUN_INIT consumes this after
// class/difficulty selection so the normal hero flow remains authoritative.
extern u8 title_stage_warp;

void        title_enter(void);
void        title_exit(void);
screen_id_t title_tick(u8 keys, u8 pressed);
void        title_draw(void);

void        title_cheat_reset(void) BANKED;
u8          title_cheat_code_input(u8 key) BANKED;
void        title_cheat_begin(void) BANKED;
void        title_cheat_draw(void) BANKED;     // once a frame while it is up
// UP and B held on the main title open the Rift Index (#1817); with A as well,
// for ten seconds, they unlock Solmar until power-off (#1930). Called on an A or
// B press and while title_hold is set; BUSY means the frame's keys are taken.
extern u8   title_hold;
#define TITLE_HOLD_NONE 0
#define TITLE_HOLD_BUSY 1
#define TITLE_HOLD_OPEN 2
#define TITLE_HOLD_RUSH 3        // B was alone
#define TITLE_HOLD_CONTINUE 4    // A was alone
#define TITLE_HOLD_DUEL 5        // DOWN and B: Solmar's duel (#1915)
// Solmar is unlocked: his duel's hint is up. Read as the title opens and at
// the unlock; the hint blinks with `beat`.
extern u8   title_duel;
void        title_duel_enter(void) BANKED;
void        title_duel_hint(u8 beat) BANKED;
extern u8   title_flash;
u8          title_rift_hold(u8 keys, u8 pressed) BANKED;
screen_id_t title_cheat_tick(u8 pressed) BANKED;
// Records and the best Boss Rush (title_records.c). `fresh` from the title,
// 0 from another of its pages: then the colours are up already. Off them with
// title_page_restore() (render/title_page.h).
void        title_records_render(u8 fresh) BANKED;
void        rush_records_render(void) BANKED;
void        title_help_dress(u8 page) BANKED;   // showing_records 2 or 3

#endif

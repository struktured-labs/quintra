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
u8          title_cheat_expects_b(void) BANKED;
void        title_cheat_begin(void) BANKED;
void        title_cheat_draw(void) BANKED;     // once a frame while it is up
// One frame of START held on the main title: 1 when it opens the Rift Index.
u8          title_start_held(u16 frames) BANKED;
screen_id_t title_cheat_tick(u8 pressed) BANKED;
// Records page (title_records.c, bank 36: bank 12 is at its floor).
void        title_records_render(void) BANKED;

#endif

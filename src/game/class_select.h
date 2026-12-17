#ifndef QUINTRA_GAME_CLASS_SELECT_H
#define QUINTRA_GAME_CLASS_SELECT_H


#include <gb/gb.h>
#include "core/types.h"
#include "game/screen.h"
#include "game/sram.h"

// CLASS_SELECT BG palettes. Shared by enter, crown blit, and VBlank attrs.
#define CS_PAL_BODY      0
#define CS_PAL_GOLD      1
#define CS_PAL_ACCENT    2
#define CS_PAL_LAVENDER  3
#define CS_PAL_ROYAL     4

extern u8 class_select_cursor;   // 0..N_CLASSES-1
extern u8 class_select_easy_mode;
// VBlank work queue: attribute jobs 1..6, then palette half-bursts.
// class_select_vbl_work is nonzero while either remains.
extern u8 class_select_attr_phase;
extern u8 class_select_pal_steps;
extern u8 class_select_vbl_work;
// Lifetime trophies, snapshotted on enter so render/attr skip SRAM I/O.
// The five heroes, then Solmar (SOLMAR_TROPHY, #1302).
extern u8 class_select_hero_wins[CROWN_SLOTS];
extern u8 class_select_hero_tier[CROWN_SLOTS];

// One bounded job per frame, called at the top of class_select_tick
// (right after loop_run's input_poll) while LY is still in VBlank.
void        class_select_vblank_step(void) BANKED;
// Build the page-dependent attribute rows (name, stats) after render().
void        class_select_attr_prepare(void) BANKED;
// Attribute rows filled by class_select_attr_prepare (bank 27).
#include "game/spawn_reach.h"
// Borrowed scratch (spawn_reach.h): no WRAM of their own.
#define cs_row_name(i) (SCRATCH_CS_ROWS + (u8)((i) * 20))
#define cs_row_stats (SCRATCH_CS_ROWS + HERO_TROPHY_SLOTS * 20)
// Solmar's row (SOLMAR_ROW, #1302): his win count in gold or royal.
#define cs_row_solmar SCRATCH_CS_SOLMAR
// Epithet (row 8) and vow (row 15) for the cursor's vessel (lore A1).
void        class_select_draw_lore(void) BANKED;
// Selected hero's name length, cached by render() for the name row.
#define class_select_name_len SCRATCH_CS_NAME_LEN
void        class_select_enter(void);
void        class_select_exit(void);
screen_id_t class_select_tick(u8 keys, u8 pressed);
void        class_select_draw(void);

#endif

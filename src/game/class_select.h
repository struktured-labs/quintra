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
#define CS_PAL_STATS     5
#define CS_PAL_KIT       6   // the hero's body colour, dimmed (#1748)
#define CS_PAL_KIT_GOLD  7

// The kit panel's rows (class_select_rows.c) and their width.
#define CS_KIT_ROWS      5u
#define CS_KIT_W        18u
// Where the page keeps them (class_select_dress.c draws the layout).
#define CS_LIST_X1      12u   // the hero list's right edge
#define CS_STAT_Y        4u   // five stats, from here
#define CS_KIT_Y        11u   // first kit row
#define CS_VOW_Y        16u   // the kit's bottom edge

extern u8 class_select_cursor;   // 0..N_CLASSES-1
extern u8 class_select_easy_mode;
// VBlank work queue: palette half-bursts; class_select_vbl_work is nonzero
// while any remain.
extern u8 class_select_pal_steps;
extern u8 class_select_vbl_work;
// Lifetime trophies, snapshotted on enter so render/attr skip SRAM I/O.
// The five heroes, then Solmar (SOLMAR_TROPHY, #1302).
extern u8 class_select_hero_wins[CROWN_SLOTS];
extern u8 class_select_hero_tier[CROWN_SLOTS];
// The mark of a duel won, its tile loaded with the crowns'.
void twin_spark_put(u8 x, u8 y, u8 pal) BANKED;

// One bounded job per frame, called at the top of class_select_tick
// (right after loop_run's input_poll) while LY is still in VBlank.
void        class_select_vblank_step(void) BANKED;
// The page (class_select_dress.c, class_select_page.c): frames once on entry with the LCD off, the
// cells that change on every redraw, and its share of the palette caches.
void        class_select_page_dress(void) BANKED;
void        class_select_page_draw(void) BANKED;
void        class_select_page_palettes(void) BANKED;
// Hero i's list row (5 is Solmar), with his win count.
void        class_select_list_row(u8 i) BANKED;
// Kit row 0..4 (ROLE, A, B, PERK, IMMUNE) for the cursor: CS_KIT_W characters
// and a 0, into the caller's RAM.
void        class_select_row_text(u8 row, char *out) BANKED;
// The cursor's epithet (0) or vow (1) (lore A1, lore_text.c), likewise.
void        class_select_lore(u8 vow, char *out) BANKED;
void        class_select_enter(void);
void        class_select_exit(void);
screen_id_t class_select_tick(u8 keys, u8 pressed);
void        class_select_draw(void);

#endif

#ifndef QUINTRA_GAME_SOLMAR_H
#define QUINTRA_GAME_SOLMAR_H
// Solmar, the sixth hero (#1302). He is unlocked by winning Normal with all
// five heroes, or for this power-on by the class-select code (hold SELECT,
// press Up Up Down Down Left Right Left Right B A). He plays with any hero's
// attack and any hero's magic, picked on class select; see player.h's
// solmar byte for how a run carries him.
#include <gb/gb.h>
#include "core/types.h"

// Balanced: the five heroes' average, best and worst in nothing.
#define SOLMAR_HP   8u
#define SOLMAR_MP   6u
#define SOLMAR_ATK  2u
#define SOLMAR_DEF  1u
#define SOLMAR_SPD  5u

// Class select's index for Solmar (after the five heroes) and its name row,
// the free row above Wolfkin's.
#define SOLMAR_CURSOR   5u
#define SOLMAR_ROW      2u
// His class-select preview, in OBJ tiles the screen leaves free.
#define SOLMAR_PREVIEW_TILE 24u

// Class select's kit focus: the hero list, then the A row, then the B row.
#define SOLMAR_FOCUS_LIST   0u
#define SOLMAR_FOCUS_ATTACK 1u
#define SOLMAR_FOCUS_MAGIC  2u

// solmar_cs_input results for class_select_tick.
#define SOLMAR_CS_NONE    0u   // not handled: run the normal input
#define SOLMAR_CS_EATEN   1u   // handled, nothing to redraw
#define SOLMAR_CS_REDRAW  2u   // handled, redraw the screen
#define SOLMAR_CS_START   3u   // start the run as Solmar

extern u8 solmar_session_unlock;  // the code was entered since power-on
extern u8 solmar_focus;           // SOLMAR_FOCUS_*
extern u8 solmar_pick_atk;        // hero (0..4) whose attack he carries
extern u8 solmar_pick_mag;        // hero (0..4) whose magic he casts
extern u8 solmar_visible;         // his row is on class select

// Shown on class select: the code this power-on, or a Normal win with each
// of the five heroes (class_select_hero_tier, snapshotted on enter).
u8 solmar_unlocked(void) BANKED;
// Class select's input while SELECT is held (the code) or while the cursor
// is on Solmar (the kit picks). SOLMAR_CS_*.
u8 solmar_cs_input(u8 keys, u8 pressed) BANKED;
// Class select entered: back to the list, code progress reset, his preview
// art loaded.
void solmar_cs_enter(void) BANKED;
// Mid-run swap (#1767). The Pack's KIT page (solmar_kit.c), after B ITEMS.
extern u8 solmar_kit_open;
extern u8 solmar_kit_row;                // 0 the attack hero, 1 the magic hero
void solmar_kit_draw(void) BANKED;       // the two picks and their copy
void solmar_kit_enter(void) BANKED;
u8 solmar_kit_tick(u8 pressed) BANKED;   // 0 stay, 1 to the room, 2 next page
// The next (or, with back, previous) hero for his A attack.
// 0: no other hero's attack can stand where he is.
u8 solmar_swap(u8 back) BANKED;
void solmar_trait(u8 on) BANKED;         // his SPD for Wolfkin's attack
extern u8 solmar_swap_from;              // attack hero to settle, +1; 0 none
void solmar_swap_settle(void) BANKED;    // room_enter, before the hero's art

#endif

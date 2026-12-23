// Boss Rush page dressing: the framed build screen before fight 1, framed
// gift cards with 16x16 item icons on the intermission, and a framed boss ladder with marks and the hero's portrait
// on the results page. boss_rush.c (bank 39) keeps the text; this module
// (bank 17) owns the tiles, colours and sprites around it.
#ifndef QUINTRA_GAME_RUSH_GIFT_H
#define QUINTRA_GAME_RUSH_GIFT_H

#include <gb/gb.h>
#include "core/types.h"

// Card i (0..2) spans rows RUSH_CARD_TOP(i)..+3; its name sits on +1 and
// its effect on +2, both from column RUSH_CARD_TEXT_X.
#define RUSH_CARD_TOP(i) ((u8)(3u + (u8)((i) * 4u)))
#define RUSH_CARD_TEXT_X 6u

// The build screen (#1708): VESSEL and STATS side by side, then STARTING KIT
// and FIRST FOE, then the controls. boss_rush.c writes the names:
#define RUSH_REVEAL_NAME_Y   4u    // hero name, centred in columns 1..8
#define RUSH_REVEAL_KIT_Y    7u    // four kit rows from here
#define RUSH_REVEAL_KIT_X    5u
#define RUSH_REVEAL_FOE_Y   13u    // first boss; the seed is one row below
#define RUSH_REVEAL_FOE_X    3u
#define RUSH_KIT_ROWS        4u
#define RUSH_KIT_NONE     0xFFu
// Behind the palette veil, before the names: it colours every cell and
// draws the frames, labels, stats, icons and controls. kit[0] is the A weapon
// (class id for the starter, else rush card id), then the B tool and relics.
void rush_gift_dress_reveal(const u8 *kit) BANKED;
// The lines that differ between a ranked run (first = 0) and practice from
// arena `first`: the title, the foe panel's text rows and the A line. Safe
// with the LCD on; the caller then writes the foe's name.
void rush_gift_reveal_mode(u8 first) BANKED;
// Behind the veil, after the text and palette_bg_fill_attrs(0).
void rush_gift_dress_cards(const u8 *offer, u8 cursor) BANKED;
// LCD on: recolour the cards and icons for a new cursor (attrs + OAM only).
void rush_gift_select(u8 cursor) BANKED;
// Behind the veil. beaten = fights won; failed = died at fight `beaten`;
// first = arenas a practice run skipped (0 for a ranked run).
void rush_gift_dress_results(u8 beaten, u8 failed, u8 first) BANKED;
// Park the OAM slots these pages use.
void rush_gift_hide(void) BANKED;

#endif

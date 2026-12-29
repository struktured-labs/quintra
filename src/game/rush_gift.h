// Boss Rush page dressing (the build screen is rush_build.h): framed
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

// Behind the veil, after the text and palette_bg_fill_attrs(0).
void rush_gift_dress_cards(const u8 *offer, u8 cursor) BANKED;
// LCD on: recolour the cards and icons for a new cursor (attrs + OAM only).
void rush_gift_select(u8 cursor) BANKED;
// Behind the veil. beaten = fights won; failed = died at fight `beaten`;
// first = arenas a practice run skipped (0 for a ranked run).
void rush_gift_dress_solmar(u8 won) BANKED;
void rush_gift_dress_results(u8 beaten, u8 failed, u8 first) BANKED;
// For rush_build.c. Behind the veil: the frame tiles, the ruled title row in
// BG palette `title_pal`, and every sprite parked.
void rush_gift_frame(u8 title_pal) BANKED;
// OBJ palette `slot` = the colours of gift `id`.
void rush_gift_palette(u8 slot, u8 id) BANKED;
// Park the OAM slots these pages use.
void rush_gift_hide(void) BANKED;

#endif

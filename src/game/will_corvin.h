#ifndef QUINTRA_GAME_WILL_CORVIN_H
#define QUINTRA_GAME_WILL_CORVIN_H

#include <gb/gb.h>
#include "core/types.h"

// Murderstorm Eclipse's art and feather paths (#1681). will_maxfx.c (bank
// 30) runs the art: its beats, hits and draws. This file is the part that
// needs none of its state, kept out of a bank every hero's art shares.

// OBJ tiles 200..203 (feather, glint, Effigy x2) and OBJ palette 2.
void will_corvin_load(void) BANKED;
// Blank the Effigy's two tiles: the carrier that holds them stays live.
void will_corvin_hide_effigy(void) BANKED;

// The four feathers' centres (world px) and OAM flips for this tick.
extern i16 corvin_x[4], corvin_y[4];
extern u8 corvin_prop[4];
// L3 / L4: out on the diagonals from (cx, cy), back onto (px, py) at f28..40,
// then an X-crest there.
void will_corvin_blades(u8 t, i16 cx, i16 cy, i16 px, i16 py) BANKED;
// A Will wash changed the floor from `old`: a BG-tile Colossus's ground
// follows it. Every hero's wash calls it.
void will_wash_bodies(const u16 *old) BANKED;
// L1 / L2: a fan ahead along the aim (dx, dy), 60 px out.
void will_corvin_fan(u8 level, u8 t, i8 dx, i8 dy, i16 cx, i16 cy) BANKED;

// Corvin's L4 Murderstorm Eclipse, the readability pass (#1681, max-Will
// levels spec 4 and 8): a tall shadow pillar with side rays (a 4-way
// corona) where the four feathers snap shut. Cosmetic only: the eclipse's
// hits are will_maxfx.c's, so a crowd or a Serpent that leaves no cell free
// costs the look and nothing else.
#define WILL_CORONA_OAM_LO 24
#define WILL_CORONA_OAM_HI 32
#define WILL_CORONA_CELS   8

// OBJ tiles 201 (pillar) and 202 (side ray), and OBJ palette 2.
void will_corona_load(void) BANKED;
// Draw at world (x, y). step 0..7 is the ticks since the snap; anything
// higher only parks the cells. Takes only cells of 24..31 no other pass
// uses this build. Returns the first cell it lit, or WILL_CORONA_OAM_HI.
u8 will_corona_draw(i16 x, i16 y, u8 step) BANKED;

#endif

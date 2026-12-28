#ifndef QUINTRA_BOG_ROOTS_H
#define QUINTRA_BOG_ROOTS_H
// Bogheart's roots (#1905): a spider's web of cracks over the whole arena that
// fills with sap and bursts into roots.
// Spec: docs/superpowers/specs/2026-12-27-bogheart-roots.md
//
// The web is laid once, round where the hero stands when the cast begins: one
// strand through them, one five tiles out on each side, and from Act II rings
// round the heart that tie the strands together. Nothing but the hero's own
// strand comes within BR_CLEAR tiles of them, so a step to either side is
// always a way out, and standing still never is.
// All of it is BG tiles; room_tilemap is never written.
#include <gb/gb.h>
#include "core/types.h"

#define BR_CELLS 140             // the most tiles a web has
#define BR_CLEAR 3               // free tiles kept each side of the hero's strand
// Ticks of each stage (Easy: the warnings half as long again).
#define BR_CRACK 40
#define BR_SAP   32
#define BR_LIVE  24
#define BR_LIMP  16
// Then the hero's own strand stays up, live, and the rest is gone: going back
// to the spot costs more than moving on. Shorter than an act's four beats.
#define BR_STAY_1 200
#define BR_STAY_2 130            // both end before the next bog water
#define BR_STAY_3 120            // the flood waits for it
#define BR_STAY_4 90
#define BR_WILT  12              // its last ticks: limp, harmless

// br_stage
#define BR_NONE   0
#define BR_CRACKS 1              // the cracks run out: harmless
#define BR_FILLS  2              // sap fills them: harmless
#define BR_ROOTS  3              // roots: they hurt
#define BR_LIMPS  4              // limp, then floor again; the hero's strand hurts
#define BR_STAYS  5              // that strand alone, until it wilts too

extern u8 br_stage;
extern u8 web_t;                  // ticks left in this stage
extern u8 br_n;                  // tiles in the web
extern u8 br_drawn;              // of them, drawn in this stage
extern u8 web_x[BR_CELLS];        // boss_overlay's ROOTS guest: read only while
extern u8 web_yk[BR_CELLS];       // br_stage is set. Bit 7 of x: the hero's
                                 // own strand. y in the low nibble.

void bog_roots_reset(void) BANKED;       // a fight's spawn: no VRAM
void bog_roots_cast(u8 act) BANKED;
// One tick. BR_TICK_HURT: the hero stands on a live root. BR_TICK_DONE: the
// floor is back (the caller draws its own floor pieces again).
#define BR_TICK_HURT 1
#define BR_TICK_DONE 2
u8 bog_roots_tick(void) BANKED;
void bog_roots_clear(void) BANKED;       // called off: floor at once
// Draw the web again over tiles x..x+w-1, y..y+h-1, or everywhere (w 0:
// after a room draw, which also relit the palettes and may own the tiles).
void bog_roots_repaint(u8 x, u8 y, u8 w, u8 h) BANKED;

#endif

#ifndef QUINTRA_OBJ_BAND_H
#define QUINTRA_OBJ_BAND_H

// Sprites never draw over the bottom HUD row (#760).
//
// The HUD is the window at WY = 136, and the CGB window cannot cover OBJ, so
// a body at the camera's bottom edge painted its feet across the hearts and
// digits. game/loop.c clips in hardware instead of per entity: an LY = 135
// STAT interrupt turns OBJ off for the band and VBlank turns it back on.
//
// The VBlank restore only undoes the band's own cut. The cut is marked in LYC
// itself (OBJ_BAND_CUT_LYC, a line that cannot come round before the VBlank
// restore), so the clip costs no WRAM: the stack sits at its floor. Code that
// hides sprites must use OBJ_HIDE(), never a bare HIDE_SPRITES: a hide that
// landed inside the band would otherwise be undone at the next VBlank.
// scripts/check_obj_band.py gates this on every link.

#include <gb/gb.h>
#include "core/types.h"

#define OBJ_BAND_Y        136u   // the HUD window's first line
#define OBJ_BAND_LYC      135u   // armed: the STAT interrupt fires a line early
#define OBJ_BAND_CUT_LYC  134u   // OBJ is cut; VBlank restores it

// Home bank (game/loop.c): one 3-byte call per site keeps banked code small.
// It runs __critical, which ends in an unconditional ei: do not call it from
// inside a CRITICAL block or with interrupts deliberately off.
void obj_band_hide(void) NONBANKED;
#define OBJ_HIDE() obj_band_hide()

#endif

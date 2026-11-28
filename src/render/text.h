#ifndef QUINTRA_TEXT_H
#define QUINTRA_TEXT_H

#include <gb/gb.h>

#include "core/types.h"

// Tiny console helpers for the handful of non-gameplay screens.  Keeping
// formatted I/O out of the cartridge avoids pulling the full stdio formatter
// into always-mapped ROM bank 0.
void text_write(const char *text) NONBANKED;
// One character; punctuation is drawn from scratch tiles (font_min has none).
void text_putc(char c) NONBANKED;
void text_plus(void) BANKED;
u8 text_glyph(char c) BANKED;
// Cleared by loop_switch: a new screen must redraw the punctuation tiles.
extern u16 text_glyph_have;
void text_u16(u16 value) BANKED;
void text_digit(u8 value) BANKED;

#endif

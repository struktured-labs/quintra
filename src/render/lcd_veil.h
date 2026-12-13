// LCD-on blanking for room rebuilds (#1029). See lcd_veil.c.
#ifndef QUINTRA_RENDER_LCD_VEIL_H
#define QUINTRA_RENDER_LCD_VEIL_H

#include <gb/gb.h>
#include "core/types.h"

// Black every BG palette and hide sprites, leaving the LCD on (turning it
// on if a caller had it off). Until lcd_veil_down, palette loads only
// update the WRAM shadows. Replaces DISPLAY_OFF before a rebuild.
void lcd_veil_up(void) BANKED;
// Commit the shadowed palettes and show the rebuilt screen. Replaces
// DISPLAY_ON after the rebuild; a no-op veil still turns the LCD on.
void lcd_veil_down(void) BANKED;

#endif

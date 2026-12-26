#ifndef QUINTRA_RENDER_HEXA_OPEN_H
#define QUINTRA_RENDER_HEXA_OPEN_H
// How Hexa Dragmar's open head looks (#1818): its strike pose hanging a cell
// low, on the heart's palette 6. The shut heart, stone anyway, is on the
// body's palette 5 meanwhile. Map cells only; no tile or colour of its own.
#include <gb/gb.h>
#include "core/types.h"

#define HEXA_JOLT_TICKS 6        // a hit throws it back up this long

extern u8 hexa_open_ready;       // 1 once the open head is drawn

void hexa_open_reset(void) BANKED;
void hexa_open_show(u8 h) BANKED;
// The idle head, whole, at once, and the heart back on its own palette.
void hexa_open_hide(void) BANKED;
// The death beat's end: the heart's cells go to floor.
void hexa_open_shatter(void) BANKED;
void hexa_open_jolt(void) BANKED;
void hexa_open_tick(void) BANKED;
void hexa_open_repaint(void) BANKED;

#endif

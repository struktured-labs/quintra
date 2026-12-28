#ifndef QUINTRA_DUSK_VOIDS_H
#define QUINTRA_DUSK_VOIDS_H
// Duskharrow's black holes (#1907): while the Soul Link keeps the hero from
// attacking, two spots of the floor crack, then open as 3x3-tile vortices
// that stay for many seconds. BG tiles only: his scanlines have no room for
// sprites (#1896). Spec:
// docs/superpowers/specs/2026-12-27-duskharrow-black-holes.md
//
// There are twelve spots, columns DV_COL x rows DV_ROW. The lanes between
// them are two tiles wide at least, so a way through is always open, even
// with every spot taken. At Nightfall the four corner spots stay shut: they
// touch the lanterns.
#include <gb/gb.h>
#include "core/types.h"

#define DV_SLOTS     5       // three holes, two more while old ones close
#define DV_SPOTS     12
#define DV_NONE      0xFF
#define DV_CLOSING   0       // dv_look: the floor is going back
#define DV_MARK      1       // cracked: harmless, opens in dv_warn ticks
#define DV_OPEN      2       // hurts, once all three rows are drawn
#define DV_WARN      60      // ticks cracked before a hole opens (Easy 90)
#define DV_WARN_EASY 90
#define DV_LIVE      840     // ticks a hole stays, unless a newer one needs room
#define DV_IFRAMES   60      // so a hero who stays pays once a second
#define DV_DAMAGE    2       // one heart (Easy 1)
#define DV_CAP_EASY  2
#define DV_TILE      100     // nine BG tiles, VRAM bank 1

// For the tests and the pilot.
extern u8 dv_spot[DV_SLOTS];     // 0..11, DV_NONE: free
extern u8 dv_look[DV_SLOTS];
extern u8 dv_rows[DV_SLOTS];     // rows drawn of that look (3: done)
extern u8 dv_warn[DV_SLOTS];

void voids_reset(void) BANKED;   // the fight's start: no hole; the tiles loaded
// Every boss tick. `hunting`: not in a Harvest or an act change's stagger.
void voids_tick(u8 hunting) BANKED;
void voids_close(void) BANKED;   // all of them, over the next ticks
void voids_clear(void) BANKED;   // all of them, now, and the doors' colours
void voids_repaint(void) BANKED; // after the room renderer redrew the floor

#endif

#ifndef QUINTRA_DUSK_VOIDS_H
#define QUINTRA_DUSK_VOIDS_H
// Duskharrow's black holes (#1907): while the Soul Link keeps the hero from
// attacking, spots of the floor crack, two at a time, then open as 3x3-tile vortices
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

#define DV_SLOTS     6       // four holes, two more while old ones close
#define DV_SPOTS     12
#define DV_NONE      0xFF
#define DV_CLOSING   0       // dv_look: the floor is going back
#define DV_MARK      1       // cracked: harmless, opens in dv_warn ticks
#define DV_OPEN      2       // hurts, once all three rows are drawn
#define DV_WARN      60      // ticks cracked before a hole opens (Easy 90)
#define DV_WARN_EASY 90
#define DV_LIVE      840     // ticks a hole stays, unless a newer one needs room
#define DV_IFRAMES   60
#define DV_DAMAGE    4       // two hearts: #1967, "pretty painful". Who has no
#define DV_DAMAGE_EASY 2     // more than that keeps half a heart, once
// Then the hole spits the hero out toward the open side, and closes.
#define DV_SPIT_TICKS 8
#define DV_SPIT_PX   4       // a tick
// The pull (#1967). Beside an open hole the hero drifts toward its middle by a
// share of their own walk: a pixel for every so many fifths of SPD. Walking makes
// 1 for 5, so both are weaker than any hero's walk, slowed or not. Only the
// nearest hole pulls. At 14 and 8 an average pilot won 3 of 80: a lane's middle is
// 24 px from a hole, and who stopped there was in within half a second.
#define DV_PULL_R    28      // px from the middle: two tiles past the rim
#define DV_PULL_NEAR 20      // inside this it is the strong one
#define DV_PULL_FAR_ACC  20  // a quarter of a walk
#define DV_PULL_NEAR_ACC 11  // not quite half
#define DV_CAP_EASY  2
#define DV_STEP      23      // px from its middle: a hole opens on nobody this near
#define DV_MANY      3       // from this many open on, his volleys slow (duskharrow.c)
#define DV_TILE      100     // nine BG tiles and four of dust, VRAM bank 1
#define DV_DUST      109     // west far, near; north far, near
#define DV_ROWS      5       // three of the hole, then its upright and level arms

// For the tests and the pilot.
extern u8 dv_spot[DV_SLOTS];     // 0..11, DV_NONE: free
extern u8 dv_look[DV_SLOTS];
extern u8 dv_rows[DV_SLOTS];     // rows drawn of that look (3: the hole is; DV_ROWS: done)
extern u8 dv_warn[DV_SLOTS];
extern u8 dv_open;               // holes open now

void voids_reset(void) BANKED;   // the fight's start: no hole; the tiles loaded
// Every boss tick. `hunting`: not in a Harvest or an act change's stagger.
void voids_tick(u8 hunting) BANKED;
void voids_close(void) BANKED;   // all of them, over the next ticks
void voids_clear(void) BANKED;   // all of them, now, and the doors' colours
void voids_repaint(void) BANKED; // after the room renderer redrew the floor

#endif

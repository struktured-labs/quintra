#ifndef QUINTRA_WARP_RIFT_H
#define QUINTRA_WARP_RIFT_H
// The rift in its room (#1926): a stone dial, two tiles by two, in the floor's
// own colours. Once the room is quiet its hand goes round. Opening the Compass
// while standing on it opens the rift; two A presses go through. Where it is
// and where it leads: warp_plan.h.
#include <gb/gb.h>
#include "core/types.h"

#define WARP_RIFT_QUIET    0x01  // no enemies left: the hand turns
#define WARP_RIFT_READ     0x02  // the Compass was opened on the dial
#define WARP_RIFT_OPEN     0x04
#define WARP_RIFT_DECLINED 0x08  // said no: ask again after stepping off
#define WARP_RIFT_BACK     0x10  // the way back: its hand goes the other way

typedef struct {
    u8 x;                        // left tile + 1; 0: nothing in this room
    u8 y;                        // top tile
    u8 state;
    u8 timer;                    // passes; the hand's place in bits 5..7
} warp_rift_t;
extern warp_rift_t warp_rift;

void warp_rift_prepare(void) BANKED;          // a room is being built, traps still to come
void warp_rift_resume(void) BANKED;           // back from a page, before the redraw
void warp_rift_tick(void) BANKED;             // each quiet pass while warp_rift.x
void warp_rift_read_map(u8 enemies) BANKED;   // SELECT, on the way to the Compass
u8 warp_rift_take(void) BANKED;               // on the open rift; 1: stay
u8 warp_rift_echo_stays(void) BANKED;         // the Road Echo will not go near the way back

#endif

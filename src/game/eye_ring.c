#pragma bank 76
// The Watcher ring (#2099): the trap hunt's variant-1 body (the purple eye of
// stages 2, 5 and 8) draws a wide circle around itself, then strikes its
// line. The strike takes the Stage Reaper scythe's rule (reaper_mortal_apply):
// from full HP it leaves you on about one heart, and a second one kills on
// Normal. It comes about as often as the Reaper's scythe.
//
// The radius is picked when the circle is drawn, from where the hero stands
// then, give or take RING_JITTER: a hero who keeps still (the diagonal
// firing spot, #2096) is on the line when it strikes. Stepping RING_BAND px
// in or out clears it, and the safe side moves with the hero every cast.
// The band is the line +-RING_BAND, about a tile and a half across.

#include <gb/gb.h>

#include "audio/sfx.h"
#include "core/rng.h"
#include "core/types.h"
#include "game/entity.h"
#include "game/eye_ring.h"
#include "game/magic.h"
#include "game/player.h"
#include "game/reaper_cast.h"
#include "game/room.h"
#include "game/run_state.h"
#include "render/tiles.h"

#define RING_TELL      48      // frames of circle before it strikes
#define RING_TELL_EASY 66
#define RING_EVERY      110    // frames from a strike to the next circle
#define RING_EVERY_EASY 170
#define RING_FIRST      60     // after the name card
#define RING_MIN        24
#define RING_MAX        84
#define RING_JITTER      6
#define RING_BAND        7

u8 eye_ring_t;                 // frames left on the circle; 0 = none up
u8 eye_ring_r;                 // its radius
i16 eye_ring_x, eye_ring_y;    // its middle (the body's middle), world px
u8 eye_ring_hits;              // strikes that landed this room (tests)
static u8 ring_room;
static u8 ring_wait;

// Octagonal distance: the long leg plus 3/8 of the short one, within 7% of
// the true length, which is well inside the band.
static i16 reach(void) {
    i16 ax = (i16)player.x + 8 - eye_ring_x, ay = (i16)player.y + 8 - eye_ring_y;
    i16 lo, hi;
    if (ax < 0) ax = -ax;
    if (ay < 0) ay = -ay;
    lo = ax < ay ? ax : ay;
    hi = ax < ay ? ay : ax;
    return hi + ((lo * 3) >> 3);
}

// Eight marks on the circle, 45 degrees apart: at most two share a scanline.
static void marks(u8 tile, u8 ttl) {
    u8 r = eye_ring_r, k = (u8)(((u16)eye_ring_r * 181u) >> 8);
    i16 x = eye_ring_x - 4, y = eye_ring_y - 4;
    fx_spawn(tile, 4, x + r, y, ttl);
    fx_spawn(tile, 4, x - r, y, ttl);
    fx_spawn(tile, 4, x, y + r, ttl);
    fx_spawn(tile, 4, x, y - r, ttl);
    fx_spawn(tile, 4, x + k, y + k, ttl);
    fx_spawn(tile, 4, x - k, y + k, ttl);
    fx_spawn(tile, 4, x + k, y - k, ttl);
    fx_spawn(tile, 4, x - k, y - k, ttl);
}

static void strike(void) {
    i16 d = reach() - eye_ring_r;
    marks(SPR_FX_IMPACT, 10);
    room_shake(1, 8);
    // The scythe's own gates: i-frames and a shield spend it first.
    if (d <= RING_BAND && d >= -RING_BAND && player.hp
        && !player.iframes && !player.shield_timer) {
        eye_ring_hits++;
        reaper_mortal_apply();
    }
}

// 1 while the circle is up: the body holds still and its own cycle waits.
u8 eye_ring_tick(entity_t *e, u8 cycle_idle) BANKED {
    u8 t;
    if (ring_room != magic_room_serial) {
        ring_room = magic_room_serial;
        eye_ring_t = eye_ring_hits = 0;
        ring_wait = RING_FIRST;
    }
    if (eye_ring_t) {
        t = --eye_ring_t;
        // The marks blink, faster for the last 16 frames.
        if (t > 16 ? !(t & 7) : !(t & 3)) marks(SPR_FX_MORTAL_SCYTHE, t > 16 ? 5 : 2);
        if (t == 16 || t == 8) sfx_play(SFX_TICK);
        if (!t) {
            strike();
            ring_wait = RUN_IS_EASY() ? RING_EVERY_EASY : RING_EVERY;
        }
        return 1;
    }
    if (ring_wait) { ring_wait--; return 0; }
    // Only between its own volleys: the spiral and the circle never overlap.
    if (!cycle_idle) return 0;
    {
        i16 d;
        eye_ring_x = FIX8_TO_INT(e->x) + 8;
        eye_ring_y = FIX8_TO_INT(e->y) + 8;
        // rng & 15 folded onto -6..+6 (13..15 fold back): no u8 modulo.
        t = (u8)(rng_next_u8() & 15);
        if (t > RING_JITTER * 2) t = (u8)(t - 3);
        d = reach() + (i16)t - RING_JITTER;
        if (d < RING_MIN) d = RING_MIN;
        if (d > RING_MAX) d = RING_MAX;
        eye_ring_r = (u8)d;
        eye_ring_t = RUN_IS_EASY() ? RING_TELL_EASY : RING_TELL;
        e->ai_data[7] = 12;                     // the body's own blink
        sfx_play(SFX_ROAR);
        marks(SPR_FX_MORTAL_SCYTHE, 5);
    }
    return 1;
}

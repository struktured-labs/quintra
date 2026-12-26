#ifndef QUINTRA_HEXA_CURTAIN_H
#define QUINTRA_HEXA_CURTAIN_H
// Hexa Dragmar's curtains (#1765, point 3), built on the shared bullet kit.
// Spec: docs/superpowers/specs/2026-12-25-hexa-curtains.md
//
// Every few seconds the beast draws one breath: no head, tail or area
// attack starts, and when the heads are still a curtain comes from the heart
// or from the two heads nearest the hero, whose mouths open first. Two take
// turns in each phase and two more once the heart is open.
#include <gb/gb.h>
#include "core/types.h"

#define HC_FIRST 45              // fours of a tick into a phase
#define HC_WARN 30               // sparks at the source before the first shot

extern u8 hexa_curtain_on;       // 0 none, 1 gathering, 2 firing
extern u8 hexa_curtain_n;        // the one shown, 0..7 (act * 2 + turn)
extern u8 hexa_curtain_force;    // tests: 1 + n plays curtain n next, 0xFF none

void hexa_curtain_reset(void) BANKED;
// Once a boss tick outside a Doom. 1: start no other attack.
u8 hexa_curtain_tick(void) BANKED;
// End the one that runs, and rest before the next.
void hexa_curtain_end(void) BANKED;

// Its parts, in the banks that have room.
// hexa_curtain_beat.c: tick t of the curtain; 0 once it is over.
u8 hexa_curtain_beat(u8 t) BANKED;
// hexa_curtain_heads.c: the two heads nearest the hero, and their mouths.
void hexa_curtain_pick(void) BANKED;
void hexa_curtain_mouths(u8 pose) BANKED;
// hexa_curtain_aim.c: the sparks before the first shot, and a source's place
// and aim (0 the heart, 1 the nearest head, 2 the next).
extern u8 hc_x, hc_y, hc_a, hc_from[3];
void hexa_curtain_warn(void) BANKED;
void hexa_curtain_aim(u8 src) BANKED;
void hexa_curtain_stream(u8 k) BANKED;   // a stream from the heart

#endif

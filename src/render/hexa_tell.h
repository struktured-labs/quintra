#ifndef QUINTRA_RENDER_HEXA_TELL_H
#define QUINTRA_RENDER_HEXA_TELL_H
// What Hexa Dragmar shows a hero who has never met it (#1765). The rules are
// enemy_hexa.c's and unchanged: the heads are armour, the hatchlings are the
// way in, and the heart takes hits only once it opens.
#include <gb/gb.h>
#include "core/types.h"
#include "game/entity.h"

#define HEXA_BEAT_TICKS 44       // one lub-dub of the open heart
#define HEXA_CLINK_REST 14       // ticks between two clinks

extern u8 hexa_clinks;           // test-visible: clinks and heartbeats so far
extern u8 hexa_beats;

void hexa_tell_reset(void) BANKED;
// Every fight tick: the opening word, the flicker, the open heart's beat and
// its edge arrow.
void hexa_tell_tick(void) BANKED;
// A hatchling fell: the heart answers, a flicker and a ping.
void hexa_tell_fell(void) BANKED;
// A phase begins (its word), or the heart opens.
void hexa_tell_phase(void) BANKED;
// A hero shot while the heart is shut: on the heart or a head it clinks.
void hexa_tell_clink(const entity_t *shot) BANKED;
// A marker over every hatchling on screen, and over the open heart.
u8 hexa_tell_draw(u8 oam) BANKED;

#endif

#ifndef QUINTRA_WYRM_CLAWS_H
#define QUINTRA_WYRM_CLAWS_H
// Rimeweaver's second phase (#1904), Acts III and IV. At half health his limbs
// tear off: the claws circle him, and each cycle opens with one beat:
//   spiral  both claws stop and flash, two arms of stars turn out of his mouth
//   lances  one claw stops and flashes, three needles down one line
//   shard   frost gathers at his mouth, a slow orb that bursts
//   core    both claws bow beneath his mouth, a pearl any hero can bat back:
//           it opens his head, shut or not (bullet_home.c)
// With the hero close under his mouth, the claw farther from them stops, flashes
// and throws the beat instead: what flashes is what shoots.
// Spec: docs/superpowers/specs/2026-12-27-rimeweaver-limbs-phase-two.md
#include "core/types.h"

#define WY_BEAT_TELL 28          // ticks from a beat's sign to its first shot (Easy x1.5)
#define WY_BEAT_FAR  56          // px: nothing starts nearer to the hero
#define WY_CORE_OPEN 60          // ticks his head stands open after a batted core
#define BEAT_SPIRAL 0
#define BEAT_LANCES 1
#define BEAT_SHARD  2
#define BEAT_CORE   3
#define BEAT_NONE   4            // the hero is too near for all of them

extern u8 wy_claw_x[2], wy_claw_y[2];   // top-left, room px
extern u8 wy_claws;              // 1 while they fly
extern u8 wy_beat_kind;          // BEAT_*

// Every tick of the fight, after his own.
void wyrm_claws_tick(void) BANKED;
// Their sprites (at most two a line); returns the next OAM slot.
u8 wyrm_claws_draw(u8 oam, u8 palette) BANKED;
// Tick t of an idle or a glide in Acts III and IV; 1 when its beat is over.
u8 wyrm_beat_tick(u8 t) BANKED;
// Tick t of an open head: a claw's three lances over it, in Acts III and IV.
void wyrm_guard_tick(u8 t) BANKED;
// A batted core is home: he is stunned with his head open (frost_wyrm.c).
void wyrm_core_home(void) BANKED;

#endif

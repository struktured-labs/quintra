#ifndef QUINTRA_GOLEM_BEARS_H
#define QUINTRA_GOLEM_BEARS_H
// The Sun Golem's bear (#1908): in Acts II and III his third fist drops to the
// floor, curls up and unrolls as a bear. While it is out that fist is gone, and
// it counts as one of the SG_FIST_ATTACKERS, so it takes the place of a blow.
// One at a time: with two in Act III 5.5% of his bullets were not drawn (0.9%
// without any). Spec:
// docs/superpowers/specs/2026-12-28-golem-bears.md
//
// A bear lives in its fist's own five bytes (golem_huge.h): x, y (the 24x16
// body's top-left), GH_FH hits left (height while it drops), GH_FS its state
// (0x80: it faces right), GH_FT ticks.
#include <gb/gb.h>
#include "core/types.h"
#include "game/entity.h"
#include "game/golem_fuse.h"
#include "game/golem_huge.h"

#define GH_BEAR       8          // this state and up: a bear
#define GH_BEAR_DROP  8          // over its glowing mark, then down
#define GH_BEAR_CURL  9          // lies curled and shakes: harmless
#define GH_BEAR_WALK 10
#define GH_BEAR_REAR 11          // reared up: the tell
#define GH_BEAR_LUNGE 12
#define GH_BEAR_REST 13          // winded after the lunge

#define BEAR_FIRST_WAIT   90     // in 4s of ticks: into the act
#define BEAR_WAIT        225     // after one leaves
#define BEAR_LIFE        180     // then it goes home by itself
#define BEAR_MARK_TICKS   30
#define BEAR_HEIGHT       48     // px over its mark
#define BEAR_CURL_TICKS   60
#define BEAR_TELL         40     // a player's 21 to react and 14 px to walk
#define BEAR_TELL_EASY    60
#define BEAR_LUNGE_PX      4     // a tick
#define BEAR_LUNGE_TICKS   8     // 32 px
#define BEAR_REST_TICKS   60
#define BEAR_REACH        44     // px of the hero, on its row: it rears up
#define BEAR_AWAY         64     // px from the hero to its mark
#define BEAR_HITS          4     // Easy 2
#define BEAR_HURT          2     // half-hearts a lunge costs (Easy 1)
#define BEAR_TOUCH         1

// Is one out? (sg_live only.)
#define SG_BEAR_OUT() ((sun_state[SS_FIST2 + GH_FS] & 0x7F) >= GH_BEAR)

// golem_huge.c, for the third fist before its own tick: 1 when it is a bear, or
// has just become one. While `busy` (a signature, the stagger, a Judgment's or
// a fusion's call) none comes and the one out goes home.
u8 golem_bear_tick(u8 busy) BANKED;
// Its 6 OBJ from oam; returns the next slot.
u8 golem_bear_draw(u8 oam, u8 prop) BANKED;
// 1 if a hero shot meets the bear: it is spent.
u8 golem_bear_shot(const entity_t *p) BANKED;

#endif

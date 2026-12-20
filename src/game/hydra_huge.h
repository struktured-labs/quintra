#ifndef QUINTRA_HYDRA_HUGE_H
#define QUINTRA_HYDRA_HUGE_H
// Huge Hydra (#1306 part B): a BG coil under the north wall with three
// sprite heads on sprite necks. Spec: docs/superpowers/specs/2026-12-15-huge-hydra.md
// The statue flag, box, clock and OBJ-loaded flag are golem_huge.h's.
#include <gb/gb.h>
#include "core/types.h"
#include "game/entity.h"
#include "game/golem_huge.h"
#include "render/hydra_huge_gen.h"

// Coil placement in the 28x17 arena.
#define HH_X0   ((28 - HH_W) / 2)
#define HH_Y0   1
#define HH_PX_X ((i16)HH_X0 * 8)
#define HH_PX_Y ((i16)HH_Y0 * 8)
#define HH_PX_W ((i16)HH_W * 8)
#define HH_PX_H ((i16)HH_H * 8)
// The core's 32x32 top-left: its volley origin (x+12, y+12) is the coil's
// heart, between the three necks.
#define HH_CORE_X (HH_PX_X + (HH_PX_W >> 1) - 12)
#define HH_CORE_Y (HH_PX_Y + 8)

// Head state in SCRATCH_GOLEM[0..11]: per head x, y (the 16x16 top-left,
// world px), state, timer.
#define HH_HEAD_BYTES 4
// hydra_huge_shot's answer (#1352): 0 a miss, 1 a living head, HH_SHOT_COIL
// the coil caught it. combat.c hands a coil catch to hydra_huge_coil_hit;
// a carrier aimed at the core (magic.c hit_body spells, Will, Vortex, the
// hookshot strike) skips this test and still hurts.
#define HH_SHOT_COIL  2
#define hh_head(i)    (SCRATCH_GOLEM + (i) * HH_HEAD_BYTES)
#define HH_HX 0
#define HH_HY 1
#define HH_HS 2
#define HH_HT 3

// Head states.
#define HH_IDLE  0
#define HH_AIM   1   // drifts over the hero; the last frames hold still
#define HH_LUNGE 2   // strikes at the marked spot, down or up to the hero (#1367, #1391)
#define HH_BITE  3   // holds at the bottom of the strike
#define HH_BACK  4   // draws back to its rest
#define HH_DEAD  5   // withered at an act change

// procgen: place the core, reset the heads.
void hydra_huge_spawn(entity_t *core) BANKED;
// golem_huge_stamp, in a Hydra arena: upload and draw the coil, set the box.
void hydra_huge_stamp(void) BANKED;
// boss_tick: pin the core, wither heads by act, move the heads.
void hydra_huge_tick(entity_t *core, u8 busy) BANKED;
// #1584 (hydra_bar.c): wither head i early (refused for the last one), and
// 1 while any head aims, strikes or draws back.
void hydra_huge_wither(u8 i) BANKED;
u8 hydra_huge_heads_busy(void) BANKED;
u8 hydra_shut(u8 j) BANKED;      // #1584: every head shut (no box to hit)
// large_boss.c: shots hit a living head; a striking head hurts on touch;
// the heads and necks draw from oam (24 OBJ at most).
u8 hydra_huge_shot(const entity_t *shot) BANKED;
// combat.c, when hydra_huge_shot says HH_SHOT_COIL for player shot i (slot
// j is the Hydra): spend the shot as a
// Colossus guard refusal does: tick, impact spark, pierce, no damage, no
// cap, credit or roll. A cut already locked out of the Hydra, and a shot
// that never hits (hookshot in flight, fuse bomb, boomerang), pass on.
// Returns 1 when the shot is gone.
u8 hydra_huge_coil_hit(entity_t *shot, u8 i, u8 j) BANKED;
u8 hydra_huge_contact(void) BANKED;
u8 hydra_huge_draw(u8 oam) BANKED;

#endif

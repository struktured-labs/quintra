#ifndef QUINTRA_HYDRA_HEADS_H
#define QUINTRA_HYDRA_HEADS_H
// The Blood Hydra's three heads, each with its own look and attack (#1909).
// Spec: docs/superpowers/specs/2026-12-28-hydra-heads.md
//
//   0 Lance (left, amber): three fast needles along one line, fixed as its
//     jaw opens
//   1 Bloom (middle, magenta): a slow orb that bursts into a ring
//   2 Tusk (right, white): a pearl the hero can bat back; home, it throws
//     every head open (bullet_home.c)
//
// One attack at a time: a warning with the jaw open, the shots, then the head
// hangs open. A withered head's stump makes the same attack with a glow for a
// warning, so all three last to the end.
#include <gb/gb.h>
#include "core/types.h"

#define HY_LANCE 0
#define HY_BLOOM 1
#define HY_TUSK  2
#define HY_WARN  32              // Easy: half as long again
// A head rears up to here while it warns (its top, px): off the hero, so the
// lowest head can attack a hero right below it.
#define HY_REAR_Y ((u8)(HH_PX_Y + HH_PX_H + 6))
#define HY_NEAR  24
#define HY_GAPE  40              // a head hangs open after its attack
#define HY_REEL  60              // and every head after a batted pearl
#define HY_LANCE_GAP 8
// Fury (Normal campaign): HY_STREAK hits on him without losing health, and for
// HY_FURY ticks at least; then until the hero loses some. It punishes greed:
//   - the heart's fans, each with a second wave through the first one's gaps,
//     and its hose; outside a fury the Lance has those beats;
//   - the Lance shoots a second volley, aimed anew, and answers every other beat;
//   - the Bloom's orb leaves a second ring in the first one's gap;
//   - he hardly rests between bites and hardly sticks after one, and bites no
//     longer wait for attacks nor attacks for bites;
//   - beats and Blood Rain come faster, and heads close sooner.
//   - after HY_TOOK hits he snaps every scale shut for HY_GUARD ticks (a batted
//     pearl throws them open again): the one part that makes the fight longer.
// From half the streak on, the Lance also answers a batted pearl.
#define HY_STREAK 10
#define HY_FURY  900u
#define HY_TOOK  5
#define HY_GUARD 90
#define HY_WAVE  28              // from a furious fan to its second wave
#define HY_AGAIN  30             // from one volley to the next, the new aim fixed
#define HY_RING2  26             // and from a burst to its second ring
#define HY_SHORT(t) (hy_fury ? (u8)((t) - ((t) >> 2) - ((t) >> 3)) : (u8)(t))
#define HY_PEARL_GAP 40

// Each head's OBJ palette | bank 1: a needle's, an orb's and a pearl's
// (bullet_kit.c). Both files that draw keep the table in their own bank.
#define HY_PALS { 0x0D, 0x0B, 0x0A }

// Sprite tiles, VRAM bank 1: 8 a head (shut, open), then these.
#define HY_TILE       40
#define HY_TILE_NECK  (HY_TILE + 24)
#define HY_TILE_CAP   (HY_TILE + 25)
#define HY_TILE_GLOW  (HY_TILE + 26)   // the Lance stump's, then the Tusk's
#define HY_TILES      28

extern u8 hy_att;                // the head attacking + 1, 0 none
extern u8 hy_t;                  // ticks to its next shot
extern u8 hy_wants;              // a volley waits for a bite to end
extern u8 hy_fury;               // greed has made him furious
extern u8 hy_guard;              // ticks his scales stay shut
extern u8 hy_wave, hy_wave_a;    // a furious fan owes its second wave, there
extern u8 hy_next;               // the head whose beat is next + 1: it does not bite
// What an idle head had left of its rest when it shot: it goes on with that, or a
// head that shoots often would never bite.
extern u8 hy_rest[3];
extern u8 hy_answer;             // the Lance owes a batted pearl its answer
extern u8 hy_reel;               // ticks since a pearl came home, counting down

void hydra_heads_spawn(void) BANKED;     // a new fight
void hydra_heads_reset(void) BANKED;     // an act change, Bloodtide
// Head (or stump) k attacks; `more` is the act's stronger form. 0 when the
// hero is within HY_NEAR px of its mouth: nothing is spat point-blank. The
// unwarned spit kept 40; after HY_WARN ticks a lance from 24 lands on tick 42,
// and an average player and the slowest hero need 36 to be off its line.
u8 hydra_attack(u8 k, u8 more) BANKED;
void hydra_heads_tick(void) BANKED;
void hydra_fury_tick(u8 hp) BANKED;      // every tick: his health now
u8 hydra_calm(void) BANKED;              // Easy, Boss Rush, the descent
void hydra_heads_reel(void) BANKED;      // a batted pearl came home
void hydra_heads_art(u8 part) BANKED;    // a quarter of the tiles, 4 all
u8 hydra_stumps_draw(u8 oam) BANKED;

#endif

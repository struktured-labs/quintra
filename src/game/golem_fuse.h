#ifndef QUINTRA_GOLEM_FUSE_H
#define QUINTRA_GOLEM_FUSE_H
// The Sun Golem's growing fists (#1742): a third in Act II, a fourth from
// Act III, and in Act IV all four fuse now and then into one giant fist that
// charges along the hero's row into the far wall. Spec:
// docs/superpowers/specs/2026-12-24-sun-golem-fists.md
//
// Fists 0 and 1 keep their bytes in SCRATCH_GOLEM (golem_huge.h). Fists 2
// and 3 do not fit there: they, the count and the fusion live in the
// boss_overlay SUN guest after sun_golem.c's own bytes, read only while
// sg_live (scripts/check_boss_overlay.py lists the three modules).
#include <gb/gb.h>
#include "core/types.h"
#include "game/entity.h"

#define GH_FISTS_MAX 4
extern u8 sun_state[];
// Offsets into sun_state (tests and the pilot parse these lines).
#define SS_FIST2      45         // fists 2 and 3, GH_FIST_BYTES each
#define SS_FISTS      55         // fists in the fight (2..4)
#define SS_FHIT       56         // [4] hits on each raised fist
#define SS_CALL       60         // fists at rest stay there: a Judgment or a fusion is due
#define SS_FUSE_CD    61         // u16: ticks to the next fusion
#define SS_FUSE_T     63
#define SS_FUSE_X     64         // the giant fist's 32x32 top-left (px)
#define SS_FUSE_Y     65
#define SS_FUSE_DIR   66         // 0 charges right, 1 left
#define SS_FUSE_V     67
#define SS_FUSE_HELD  68         // the hero is on the knuckles
#define SS_BEAR_WAIT  69         // golem_bears.h: 4s of ticks to the next bear
#define SS_BEAR_LIFE  70         // and until those out go home
#define SS_BYTES      71         // used of the guest's BOV_SUN_BYTES
#define sg_fists (sun_state[SS_FISTS])
#define sg_call  (sun_state[SS_CALL])

// At most this many fists off their rest at once, however many there are.
#define SG_FIST_ATTACKERS 2
// A fist's rest grows with their number, so the ramp is more fists, not
// twice the blows.
#define SG_FIST_REST_3  200      // three fists (Act II)
#define SG_FIST_REST_4  250      // four (Act III)
#define SG_FIST_REST_4IV 230     // four (Act IV)
// A raised extra fist breaks in one hit; the first two take SG_FIST_HITS.
#define SG_FIST_RISE_2   58      // px: above the first two, over the same shadows

// The fusion.
#define FU_NONE   0
#define FU_GATHER 1              // the four fly together at the screen's edge
#define FU_AIM    2              // the giant follows the hero's row, then holds
#define FU_CHARGE 3
#define FU_STUCK  4              // in the wall: the heart is open
#define SG_FUSE_FIRST   420      // ticks into Act IV
#define SG_FUSE_GAP     900
#define SG_FUSE_GATHER   56
#define SG_FUSE_AIM      96      // Easy 144
#define SG_FUSE_LOCK     50      // of them held still: the tell (Easy 75)
#define SG_FUSE_SPEED     6      // px a tick at the end
#define SG_FUSE_STUCK   100      // the punish window (Easy 130)
#define SG_GIANT         32      // px

extern u8 sg_fuse;               // FU_*

// The act's fists: new ones tear loose from the torso and fly to rest.
void golem_fists_act(u8 act) BANKED;
// One tick of a slam's aim, after the hero, then its hold (golem_poise.c).
void golem_fist_aim(u8 *f) BANKED;
// How many fists are off their rest.
u8 golem_fists_moving(void) BANKED;
// The Solar Judgment's: raised over the shadows, trembling, struck by a hero
// shot (1: the shot is spent), all broken, slammed down, sent home.
void golem_fists_raise(u8 x0, u8 x1, u8 y) BANKED;   // ground marks (px)
void golem_fists_tremble(u8 low) BANKED;
u8 golem_fists_shot(const entity_t *p) BANKED;
u8 golem_fists_broken(void) BANKED;
void golem_fists_slam(void) BANKED;
void golem_fists_home(void) BANKED;

// Act IV: 1 when the next fusion is due (counts its wait down).
u8 golem_fuse_due(void) BANKED;
void golem_fuse_begin(void) BANKED;
// Every tick while sg_fuse.
void golem_fuse_tick(void) BANKED;
// Its charge (golem_charge.c).
void golem_fuse_charge(void) BANKED;
// The giant's OBJ tiles, in the fists' and idols' slots (40..55).
void golem_fuse_tiles(void) BANKED;
// 16 OBJ from oam; returns the next slot.
u8 golem_fuse_draw(u8 oam, u8 prop) BANKED;
// 1 if a hero shot meets the giant stuck in the wall: it counts as the heart.
u8 golem_fuse_shot(const entity_t *shot) BANKED;

// The heart's rays and sun shards (golem_volley.c, #1766): fires the act's next
// beat and returns the pause after it, in ticks.
u8 golem_volley(entity_t *e) BANKED;

#endif

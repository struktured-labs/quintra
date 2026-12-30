#ifndef QUINTRA_SUN_GOLEM_H
#define QUINTRA_SUN_GOLEM_H
// The Sun Golem (stage 7, skin 6): the boss bar v2 overhaul (#1583). Spec:
// docs/superpowers/specs/2026-12-19-sun-golem-overhaul.md
//
// The statue keeps its body and fists (golem_huge.c). This module adds what
// the temple does around it:
//   acts      four, at 75 / 50 / 25% (boss_phase.c FOUR_ACTS); Normal adds
//             SG_PHASE_HP at each act
//   Judgment  the Doom Strike (boss_doom.c): both fists rise over two
//             shadows, the doom's safe rectangles; the strike, then the
//             fists slam onto the shadows and the heart lies open (double
//             damage). Two hits on each raised fist (Easy one) drop them
//             early: a half strike (2) instead
//   meteors   from Act II, Sunfall meteors (boss_floor BF_COMET) on the
//             hero's trail
//   grid      from Act III, the Solar Grid: a checkerboard of 4x4-tile
//             blocks warns, then burns; Act IV flips it once straight after
//   pillars   Act III drops two temple pillars that stop hostile shots and
//             the hero (#1741)
//   idols     Acts II and IV: two Sun Idols in the side-wall sockets fire
//             slow beams until broken
//   the walk  Act IV cracks the torso, and it steps toward the hero's
//             column (golem_huge_step)
#include <gb/gb.h>
#include "core/types.h"
#include "game/entity.h"

// Normal-campaign numbers (Easy and the rush keep the stage table's HP).
#define SG_HP            230
#define SG_PHASE_HP 140     // added at each act change (Normal)
// The shut heart's share of a hit, in 24ths (sun_dealt): Wolfkin, Sauran,
// Corvin, Picsean, Vespine.
#define SG_SHARE { 8, 6, 6, 6, 6 }
#define SG_SHARE_EASY     8
#define SG_FIST_REST 170      // a fist's rest between slams, Act I
#define SG_FIST_REST_MID 130  // Acts II-III
#define SG_FIST_REST_IV 100
// A fist holds still over its mark this long: a player's time to react (21
// ticks for an average one) and to walk 11 px. At 24 (12 before that) nobody
// could dodge it on sight, and slams took 70% of the health lost in his fight.
#define SG_FIST_TELL 40
// #1874: a sweep holds still this long before it slides. The slowest hero
// (0.8 px a tick) needs 14 to step off its row, an average player 21 to react.
#define SG_SWEEP_TELL      40
#define SG_SWEEP_TELL_EASY 60
// Sunfall (colossus_signature.c), at half and at a quarter of his health: a
// square of SG_SUNFALL_R px either way of where the hero stood. The slowest
// hero (0.8 px a tick) walks out of it in 45, and an average player needs 21 to
// react. At 48 and 36 ticks it was the last blow of a third of the lost fights.
#define SG_SUNFALL_TELL   72
#define SG_SUNFALL_R      24
// Solar Judgment.
#define SG_OMEN          180     // boss_doom_begin_len (Easy x1.4 there)
#define SG_JUDGE_GAP    1200     // ticks between two Judgments
#define SG_JUDGE_LEAD    420     // the first comes this far into its act
#define SG_FIST_HITS       2     // hits on each raised fist to drop it (Easy 1)
#define SG_FIST_RISE      40     // px a raised fist hangs over its shadow
#define SG_DROP_WAIT      30     // ticks after the strike before the slam (Easy 45)
#define SG_OPEN           60     // the recovery: the heart takes hits double
#define SG_SHADOW_W        4
#define SG_SHADOW_H        3
// Sunfall meteors.
#define SG_METEOR_TICKS 420
#define SG_METEOR_TICKS_IV 300
#define SG_METEOR_WARN    48
#define SG_METEOR_LIVE   120
// The Solar Grid.
#define SG_GRID_TICKS 480
#define SG_GRID_TICKS_IV 360
#define SG_GRID_WARN      60     // Easy 90
#define SG_GRID_BURN      40
#define SG_GRID_CELLS     24     // cells repainted a tick
// Sun Idols.
#define SG_IDOL_HP         6     // Easy 4
#define SG_IDOL_FIRE 210
#define SG_IDOL_WARN      40
// The walk.
#define SG_CRACK_TICKS    60
#define SG_WALK_TICKS    120
#define SG_WALK_MAX        4     // tiles either way of the plinth

// The temple pillars, in tiles: 2x2 each, clear of the shadows' rows 9..11
// and the torso's 1..8, with a walkway below them.
#define SG_PIL_X0          8
#define SG_PIL_X1         18
#define SG_PIL_Y          12

// Bank-1 BG tile ids nothing loads in the Golden Temple arena (Riftwild-only
// 64..99, past Cinder's 64..71): the pillar's four, then the torso cracks.
#define SG_PILLAR_TILE    72
#define SG_CRACK_TILE     76
#define SG_CRACKS          6
// OBJ tiles for the idol's two poses: the fists take 40..47 of the freed
// SPR_BOSS_BIG cells; the idols take 48..55, reloaded with the fists.
#define SG_IDOL_TILE      48

// The Judgment's state, for tests and pilots: 0 none, 1 the omen,
// 2 the recovery (the fists wait, slam, and the heart is open).
extern u8 sg_mode;
extern u8 sg_layout;             // the shadows in use (0..2)
extern u8 sg_open;               // recovery ticks left (shots land double)
extern u8 sg_hold;               // the fists are this module's (no slams)
extern u8 sg_live;               // a fight is on in this arena
// The shadows' top-left tiles per layout (tests read the tables).
extern const u8 sg_lay_x[3][2];
extern const u8 sg_lay_y;

// golem_huge_spawn: a new fight.
void sun_spawn(entity_t *e) BANKED;
// boss_phase_tick, every tick: 1 while the Judgment holds the statue.
u8 sun_tick(entity_t *e) BANKED;
// golem_huge_stamp, after the torso is drawn: pillars, grid, the omen.
void sun_stamp(void) BANKED;
// golem_huge_draw: the idols after the fists; returns the next OAM slot.
u8 sun_draw(u8 oam) BANKED;
// golem_huge_tick: the idol OBJ tiles, with the fists'.
void sun_load_idols(void) BANKED;
// #1741: 1 if a hero at (x, y) would stand in a standing pillar. The feet box
// and the reason it is a box and not a tile are GOLEM_STATUE_BOX's
// (golem_huge.h); its two callers ask only while a huge boss stands, and
// SUN_PILLAR_NEAR spares them the far call off the pillars' rows.
#define SUN_PILLAR_NEAR(y) (gh_statue_skin == 6 \
    && (y) + 15 >= SG_PIL_Y * 8 && (y) + 8 < (SG_PIL_Y + 2) * 8)
u8 sun_pillar_blocks(i16 x, i16 y) BANKED;
// combat.c, the kill: the temple goes quiet.
void sun_fall(void) BANKED;
// combat_shot_hit.c: a shot on the open heart lands double.
u8 sun_dealt(u8 j, u8 dmg) BANKED;
// 1 while the Solar Grid warns or burns (#1996: the camp lob waits for it).
u8 sun_grid_up(void) BANKED;

#endif

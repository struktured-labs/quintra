#ifndef QUINTRA_GAME_DUEL_H
#define QUINTRA_GAME_DUEL_H
// The Solmar duel (#1915): a hero-sized rival who borrows the heroes' attacks.
// Spec: docs/superpowers/specs/2026-12-28-solmar-duel.md
//
// He is a Colossus core (ENEMY_STONE_SENTINEL, the giant bit) with a skin of his
// own, as Hexa Dragmar is: his tick, his picture, his contact and the shots that
// meet him are this module's. He has hits, not health: a clean hit is one,
// whatever the hero's ATK. The entity's hp is DUEL_HP_UNIT a hit, for the bar.
#include <gb/gb.h>
#include "core/types.h"
#include "game/screen.h"
#include "game/entity.h"

#define DUEL_SKIN     10
#define DUEL_HEARTS    5         // the hero's in the duel, and his in each act
#define DUEL_RUSH_HITS 10        // a rush's acts: two a heart, Easy one
#define DUEL_HITS     30         // an act of the secret duel, six a heart; Easy half
#define DUEL_HP_UNIT   8
#define DUEL_HIT_CAP   2         // between two of his attacks

// What he is doing. Tests and the pilot parse these lines.
#define DU_BOW    0              // the greeting: nobody can be hurt
#define DU_WALK   1
#define DU_DASH   2              // the heroes' own: 20 px in six frames
#define DU_RAISE  3              // the sword is up, its reach is on the floor
#define DU_SWING  4
#define DU_REST   5              // winded: the hero's turn
#define DU_CLASH  6              // the blades met: both step back
#define DU_FALL   7
#define DU_SWAP   8              // the next hero shows over him: nobody can be hurt
#define DU_CAST   9              // his magic: marked spots, then they burst
#define DU_WARD  10              // motes circle: a ward, as the hero's held B
#define DU_GLOW  11              // his Convergence: the lanes are dotted
#define DU_BURN  12              // and burn

// Whom he borrows from: the hero's class_id.
#define DK_SWORD  0              // Wolfkin: the Claw Sword
#define DK_CHARGE 1              // Sauran: along his row or column to the wall
#define DK_FAN    2              // Corvin: five feathers
#define DK_BUBBLE 3              // Picsean: three bubbles that drift and hang
#define DK_STING  4              // Vespine: three darts, each at your new place

#define DUEL_BOW_TICKS   90
#define DUEL_RAISE       48      // 21 to react, 17 px at the slowest 0.8 px a tick
#define DUEL_RAISE_EASY  72
#define DUEL_SWING_TICKS 12
#define DUEL_REST        60
#define DUEL_REACH       28      // px from his middle to the hero's
#define DUEL_CLASH_NEAR  44      // px: from farther off a shot is a shot
#define DUEL_CLASH_LATE   8      // a hero's blade this late in the raise meets his
#define DUEL_DASH_CD     30      // STAGE_PERK_DASH_CD's own
#define DUEL_HURT         2      // half-hearts a sword costs (Easy 1)
#define DUEL_ACTS         3
#define DUEL_SWAP_TICKS  60
#define DUEL_REST_HARD   24      // Normal, Acts I and II
#define DUEL_REST_LAST   10      // Normal, Act III
#define DUEL_FOLLOW_II    2      // more attacks before he rests, once he answers
#define DUEL_FOLLOW_III   6
#define DUEL_SWAP_II      3      // attacks from one swap to the next: Act II, III
#define DUEL_SWAP_III     2
#define DUEL_FAN         36      // wings spread before the feathers (Easy 54)
#define DUEL_FAN_EASY    54
#define DUEL_FEATHERS     5
#define DUEL_FEATHERS_III 7      // from his sword, last act
#define DUEL_FAN_CLOSE   36      // px; nearer than that they fly one of 32 wider
#define DUEL_FAN_NEAR    44      // px; past it, from Act II, they fly one of 32 closer
#define DUEL_FAN_STEP     3      // of 32 a turn between two feathers
#define DUEL_CHARGE      44      // Easy 66
#define DUEL_CHARGE_EASY 66
#define DUEL_CHARGE_PX    4      // a tick
#define DUEL_BUBBLE      36      // Easy 54
#define DUEL_BUBBLE_EASY 54
#define DUEL_BUBBLES      3
#define DUEL_BUBBLE_LIFE 150     // ticks, the first 48 of them drifting
#define DUEL_STING       44      // each (Easy 66)
#define DUEL_STING_EASY  66
#define DUEL_STINGS       3
#define DUEL_CAST        48      // Easy 72
#define DUEL_CAST_EASY   72
#define DUEL_MARK_AWAY   40      // px between the first spot and the others
#define DUEL_CAST_EVERY   4      // of his attacks one is magic
#define DUEL_MP           6      // an act; a spell 1, a ward 2
#define DUEL_WARD_RAISE  24      // MAGIC_HOLD_FRAMES
#define DUEL_WARD_TICKS  90
#define DUEL_GLOW        72      // Easy 108
#define DUEL_GLOW_EASY  108
#define DUEL_GLOW_EVERY  720     // at most one in 12 s, Act III
// His eyes: 7 places 3 ticks apart, so he sees the hero 21 ticks late.
#define DUEL_EYES         7
#define DUEL_LEAD        14      // px to the usual side a sting is set
#define DUEL_RUSHED      24      // counts of a leaking tally, one look in 3 ticks
#define DUEL_SHY         30
#define DUEL_STILL       30      // 1.5 s on one spot
#define DUEL_FREEZE       4      // frames, when blades meet
#define DUEL_STAR_TICKS  20
#define DUEL_STAR_BIG     9      // of them at 32x32

extern u8 duel_pending;          // the title's DOWN and B: class select's run is his
extern u8 duel_on;               // this run is the duel: no save, no other room
extern u8 duel_rush;             // and a Boss Rush's eleventh fight (#1915)
extern u16 duel_fell_at;         // run_timer when he fell: the rush's split stops there
// Bytes for tests and the pilot: duel_state, its ticks, his facing (dir4: 0 N,
// 1 E, 2 S, 3 W), where he stands (px), hits left.
extern u8 duel_state, duel_t, duel_face, duel_x, duel_y, duel_hits;
extern u8 duel_act, duel_kit;    // 0..2; DK_*, whom he borrows from now
extern u8 duel_mp, duel_ward;    // his magic; ticks his ward stands
// Where the next burst or dart strikes (px, the middle): duel_marks of them.
extern u8 duel_marks, duel_mark_x[3], duel_mark_y[3];
extern u8 duel_gap;              // the Convergence's missing lane (dir8, 0 north)
extern u8 duel_spells, duel_warded;
extern u16 duel_glow_cd;
// His bubbles: middle (px) and ticks left, 0 none.
extern u8 duel_near, duel_far, duel_still, duel_sides, duel_answers;
extern i8 duel_lead;
// The hero's own hearts again: won or lost.
void duel_hearts_back(void) BANKED;
// room.c, at the end of the death beat: the title, or the rush's results.
screen_id_t duel_exit(void) BANKED;
extern u8 duel_step;
extern u8 duel_fan;                   // the middle feather's way, of 32 (0 up, clockwise)
extern u8 duel_bub_x[3], duel_bub_y[3], duel_bub_t[3];
extern i8 duel_bub_dx[3], duel_bub_dy[3];     // eighths of a px a tick

// run_init: the pending duel begins, or an ordinary run.
void duel_run_init(void) BANKED;
// room_enter: the arena, its seal over the drawn room, and the seal again when
// the Pack closes.
void duel_room_enter(void) BANKED;
void duel_stamp(void) BANKED;
// boss_tick, for his core.
void duel_tick(entity_t *core) BANKED;
// large_boss.c: his four sprites, his blade and its reach from oam on.
u8 duel_draw(u8 oam) BANKED;
// large_boss.c, a hero shot: 0 it goes on, 2 it is spent on him. The hit is his
// already.
u8 duel_shot(entity_t *shot, u8 i) BANKED;
// title_records.c: the time of the best duel won, by the twin spark.
void duel_record_line(void) BANKED;
// class_select_dress.c: on the way to the duel the page's title is its one rule.
void duel_page_line(void) BANKED;

#endif

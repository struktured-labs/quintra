#ifndef QUINTRA_STAT_CURVE_H
#define QUINTRA_STAT_CURVE_H

// The stat curve's tuning, in one place (#1268). scripts/balance_stat_curve.py
// reads these to model a thorough run's ATK/DEF/LCK per stage, and
// test_stat_curve.py holds that model to the issue's targets: about 40% of
// cap by stage 2, 55-65% by stage 5, 85-100% by stages 8-9.

// Normal kill-drop bands, out of 256 (pickup_roll_drop).
#define HEART_DROP_NORMAL     31
#define COIN_DROP_NORMAL     115
#define STAT_ORB_DROP_NORMAL   0
// #1744: Surge (Haste) was 15/256 and ignored the Capsule cooldown, so most
// of the power-ups a run saw were the same one. Capsules and Roulettes carry
// eight different faces and now take most of the band.
#define SURGE_DROP_NORMAL      5
#define WILDCARD_DROP_NORMAL   1
#define CAPSULE_DROP_NORMAL   13
#define ROULETTE_DROP_NORMAL  10
#define DROP_HEART_END     HEART_DROP_NORMAL
#define DROP_COIN_END      (DROP_HEART_END + COIN_DROP_NORMAL)
#define DROP_ORB_END       (DROP_COIN_END + STAT_ORB_DROP_NORMAL)
#define DROP_SURGE_END     (DROP_ORB_END + SURGE_DROP_NORMAL)
#define DROP_WILDCARD_END  (DROP_SURGE_END + WILDCARD_DROP_NORMAL)
#define DROP_CAPSULE_END   (DROP_WILDCARD_END + CAPSULE_DROP_NORMAL)
#define DROP_ROULETTE_END  (DROP_CAPSULE_END + ROULETTE_DROP_NORMAL)

// Easy keeps a stat relic on kills, at under half its old 8/256 (wildcard
// was 5/256). #1744 split its power-up band anew; the total is unchanged.
#define STAT_ORB_DROP_EASY     3
#define WILDCARD_DROP_EASY     3
#define SURGE_DROP_EASY        6
#define CAPSULE_DROP_EASY     17
#define ROULETTE_DROP_EASY    12
#define DROP_SURGE_END_EASY    (179 + STAT_ORB_DROP_EASY + SURGE_DROP_EASY)
#define DROP_WILDCARD_END_EASY (DROP_SURGE_END_EASY + WILDCARD_DROP_EASY)
#define DROP_CAPSULE_END_EASY  (DROP_WILDCARD_END_EASY + CAPSULE_DROP_EASY)
#define DROP_ROULETTE_END_EASY (DROP_CAPSULE_END_EASY + ROULETTE_DROP_EASY)

// Seconds between Capsule or Roulette drops (#1744: was 20).
#define DROP_COOL_SECONDS     10

// Weighted stat orb taper (pickup_map_stat_relic): a line's weight drops from
// W_FULL to W_MID to W_HIGH as the hero's stat climbs.
#define W_FULL 4
#define W_MID  2
#define W_HIGH 0
#define ATK_MID 2         // ATK earned above the class base
#define ATK_HIGH 6
#define SPD_EARNED_MID 1  // SPD earned above the class base
#define SPD_ABS_HIGH 8    // absolute SPD
#define LCK_MID 2         // absolute LCK
#define LCK_HIGH 6
#define DEF_MID 2         // absolute DEF
#define DEF_HIGH 6
// A boon relic whose stat is past its mid band is offered as this instead.
#define BOON_TAPER_ITEM 15  // Mana Gem
// Lucky Coin and Hunter's Eye boons hold until LCK reaches this: for
// Corvin and Vespine, whose class pools have no LCK relic, boons are the
// only LCK source.
#define BOON_LCK_TAPER  6
// ...and when both of a pair taper, the second is a Pack tool charge.
#define BOON_TAPER_ALT  22

// Stat ware prices, in coins. Two digits at most: the HUD offer and the
// painted tag have room for no more (hud_show_offer).
#define PRICE_SHOP_RELIC      95  // the dungeon merchant's class relic
// ...stocked only in every third dungeon: stages 3, 6 and 9.
#define SHOP_RELIC_EVERY      3
#define PRICE_SHELF_VAMP      70  // build shelf: Vamp Sigil
#define PRICE_SHELF_GLASS     60  // build shelf: Glass Fang
#define PRICE_VILLAGE_FORGE   95  // Quarter: Power Stone
#define PRICE_VILLAGE_VAMP    99  // Quarter: Vamp Sigil
#define PRICE_VILLAGE_RUNE    60  // Quarter: Mana Gem

// Enemy side of the curve (#1268), by stage index (run_state.bosses_beaten).
// An ordinary body's species HP is scaled by quarters before the depth bonus.
// Tuned on the combined #1268 + #1276 typical-build sweep (lane1/b1268):
// stage 1 softens to 3/4 and stage 2, where the slower stat curve bites
// first, to 1/2; 3-4 hold; Shadow Keep (stage 6) takes 2.25x so a mid-run
// build needs 2-4 hits; 7-8 hold at 1.75x, since with the late hit floor
// their rooms already cost 2.4-3.5 hearts; stage 9 takes 2.75x.
#define STAGE_HP_QUARTERS  { 3, 2, 4, 4, 6, 9, 7, 7, 11 }
// Raises the floor of what a hostile hit costs on Normal after DEF (1 + this)
// from Shadow Keep on, outside the Colossus arena (enemy_curve_hit_bonus).
// DEF subtracts and enemies hit for 1-2, so a pre-DEF ramp vanished into
// the minimum of 1 at mid-run DEF; this is what makes late rooms cost hearts.
// A flat +1 instead overshot stage 8's heavy hitters (45% nonexpert deaths).
#define STAGE_HIT_BONUS    { 0, 0, 0, 0, 0, 1, 1, 1, 1 }
// While that floor applies, an Orc winds up its charge this many ticks longer
// (#1660, enemy_curve.c enemy_curve_windup).
#define ORC_LATE_WINDUP    15

// Puzzle-room spawn sources (#1280, puzzle_spawner.c), by stage index. An
// unsolved Trial or Waystone puzzle room gets SPAWNER_SOURCES crystals with
// odds SPAWNER_ODDS16 in 16. Each one sends a stage enemy every
// SPAWNER_PERIOD frames while fewer than SPAWNER_CAP enemies are alive.
// Stage 1 teaches the puzzles unharassed; stages 2-3 see a quarter of rooms
// at a slow rate; from Shadow Keep's run-up (4-6) most rooms, faster; from 7
// nearly all, two sources and cap 4 by stage 8, with the room's own mixed
// roster. Easy: half again the period and one fewer alive.
#define SPAWNER_ODDS16   { 0, 4, 4, 14, 14, 14, 15, 15, 15 }
#define SPAWNER_PERIOD   { 0, 420, 400, 300, 280, 260, 220, 200, 180 }
#define SPAWNER_CAP      { 0, 2, 2, 3, 3, 3, 3, 4, 4 }
#define SPAWNER_SOURCES  { 0, 1, 1, 1, 1, 1, 2, 2, 2 }

// Prism chamber burrows (#1728, prism_spawner.c), by stage index. Every
// unsolved chamber has them. PRISM_SPAWN_PERIOD frames after the last body,
// the next one comes up beside the hero's own path while fewer than
// PRISM_SPAWN_CAP bodies stand where the hero can walk and the room holds
// fewer than PRISM_SPAWN_ROOM_CAP. Easy: half again the period, one fewer.
#define PRISM_SPAWN_PERIOD { 480, 420, 390, 340, 310, 280, 250, 225, 200 }
#define PRISM_SPAWN_CAP    { 2, 2, 3, 3, 3, 4, 4, 5, 5 }
#define PRISM_SPAWN_ROOM_CAP 10

#endif

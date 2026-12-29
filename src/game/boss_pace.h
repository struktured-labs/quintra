#ifndef QUINTRA_GAME_BOSS_PACE_H
#define QUINTRA_GAME_BOSS_PACE_H

// How fast and how hard boss bullets are, all bosses at once (#1997: "if we
// just had faster bullets in general, that would probably help with the
// difficulty level. And things should just probably hurt more").

// Speed, in quarters of the speeds each boss was tuned at: 4 is as before.
// Scales the pattern shots (boss_projectile.c) and the bullet kit's styles
// (bullet_kit.c) alike, so the mix of slow curtains and fast needles keeps its
// shape. Plain enemy shots (projectile_enemy.c) move in whole pixels and are
// left alone.
#define BOSS_SHOT_PACE 5
#define BOSS_PACED(v) ((v) * BOSS_SHOT_PACE / 4)

// Damage on Normal, in halves of each fight's tuned share of a bullet
// (fight_relief.c's colossus_hit_pct, after the heroes' own cuts): 2 is as
// before, 3 half as much again. Halves, not percent: bank 42 has no room for a
// division. Easy's single half-heart a hit and the descent are left alone.
#define BOSS_SHOT_HURT 3

#endif

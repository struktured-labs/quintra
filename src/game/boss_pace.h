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
#ifndef BOSS_SHOT_PACE
#define BOSS_SHOT_PACE 5
#endif
#define BOSS_PACED(v) ((v) * BOSS_SHOT_PACE / 4)
// Duskharrow keeps the old pace: his holes already pull and bite (#1967).
// Set at each shot's making from the fight in hand, read by the two movers.
extern u8 boss_pace_slow;
#define BOSS_PACE_SLOW() (run_state.bosses_beaten == 5 || run_state.bosses_beaten == 14)

// Damage on Normal, by boss, in quarters of each fight's tuned share of a
// bullet (fight_relief.c's colossus_hit_pct, after the heroes' own cuts): 4 is
// as before. Five quarters where the fight could take it; where the touch
// already costs a lot more (Briar Crown, the Kiln King) or the faster bullets
// alone left an average strong build 2 wins of 10 (Duskharrow), three
// quarters; as before at Bogheart, the Blood Hydra and The Unnamer. Easy's
// single half-heart a hit and the descent are left alone.
// Stages 1 to 9: Harkstone, Briar Crown, the Kiln King, Rimeweaver, Bogheart,
// Duskharrow, the Sun Golem, the Blood Hydra, The Unnamer.
#ifndef BOSS_SHOT_HURT
#define BOSS_SHOT_HURT { 5, 3, 3,  5, 4, 3,  5, 4, 4 }
#endif

#endif

#ifndef QUINTRA_GAME_BOSS_PACE_H
#define QUINTRA_GAME_BOSS_PACE_H

// How fast and how hard boss bullets are, all bosses at once (#1997: "if we
// just had faster bullets in general, that would probably help with the
// difficulty level. And things should just probably hurt more").

// Speed, in eighths of the speeds each boss was tuned at: 8 is as before.
// Scales the pattern shots (boss_projectile.c) and the bullet kit's styles
// (bullet_kit.c) alike, so the mix of slow curtains and fast needles keeps its
// shape; warnings and gaps between volleys are untouched. Plain enemy shots
// (projectile_enemy.c) move in whole pixels and are left alone. An eighth
// faster everywhere: five quarters with a quarter more damage won an average
// strong build 26 fights of 90 against main's 59.
#ifndef BOSS_SHOT_PACE
#define BOSS_SHOT_PACE 9
#endif
#define BOSS_PACED(v) ((v) * BOSS_SHOT_PACE / 8)
// The Sun Golem keeps a quarter: his touches barely rose, and his rays are
// slow. Set at each shot's making from the fight in hand, read by both movers.
#define BOSS_GOLEM_PACED(v) ((v) * 5 / 4)
extern u8 boss_pace_golem;
#define BOSS_PACE_GOLEM() (run_state.bosses_beaten == 6 || run_state.bosses_beaten == 15)

// Damage on Normal, by boss, in quarters of each fight's tuned share of a
// bullet (fight_relief.c's colossus_hit_pct, after the heroes' own cuts): 4 is
// as before. All 4 since the bosses' touches went up (#1997): a quarter more
// at five bosses and a quarter less at three cost 30 wins of 90 to 28.
// Stages 1 to 9: Harkstone, Briar Crown, the Kiln King, Rimeweaver, Bogheart,
// Duskharrow, the Sun Golem, the Blood Hydra, The Unnamer.
#ifndef BOSS_SHOT_HURT
#define BOSS_SHOT_HURT { 4, 4, 4,  4, 4, 4,  4, 4, 4 }
#endif

#endif

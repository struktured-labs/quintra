#ifndef QUINTRA_GAME_BOSS_PACE_H
#define QUINTRA_GAME_BOSS_PACE_H

// How fast and how hard boss bullets are, all bosses at once (#1997: "if we
// just had faster bullets in general, that would probably help with the
// difficulty level. And things should just probably hurt more").

// Speed on Normal, in eighths of the speeds each boss was tuned at: 8 is as
// before. Scales the pattern shots (boss_projectile.c's bp_pace table) and the
// bullet kit's styles (bullet_kit.c adds an eighth as each shot is made) alike,
// so the mix of slow curtains and fast needles keeps its shape; warnings and
// gaps between volleys are untouched. Plain enemy shots (projectile_enemy.c)
// move in whole pixels and are left alone. An eighth faster everywhere: five
// quarters with a quarter more damage won an average strong build 26 fights of
// 90 against main's 59. Easy keeps main's speed: its curtains are tuned to
// leave a hero 4 px (test_bullet_kit), and Duskharrow's third act did not.
#define BOSS_SHOT_PACE 9
#define BOSS_PACED(v) ((v) * BOSS_SHOT_PACE / 8)
// The Sun Golem keeps a quarter: his touches barely rose, and his rays are
// slow.
#define BOSS_GOLEM_PACED(v) ((v) * 5 / 4)
// Set as each shot is made, from the fight in hand, read by both movers:
// 0 main's speed, 1 an eighth faster, 2 a quarter. Only in a boss's own room
// (the Colossus arenas, Hexa Dragmar): rooms, courts, rare enemies, duels and
// the Reaper fire through the same movers and keep main's speed.
extern u8 boss_pace;
#define BOSS_PACE() ((RUN_IS_EASY() || !(run_state_is_boss_room() || hexa_boss_active)) ? 0u \
    : (run_state.bosses_beaten == 6 || run_state.bosses_beaten == 15) ? 2u : 1u)

// Damage on Normal, by boss, in quarters of each fight's tuned share of a
// bullet (fight_relief.c's colossus_hit_pct, after the heroes' own cuts): 4 is
// as before. All 4 since the bosses' touches went up (#1997): a quarter more
// at five bosses and a quarter less at three cost 30 wins of 90 to 28.
// Stages 1 to 9: Harkstone, Briar Crown, the Kiln King, Rimeweaver, Bogheart,
// Duskharrow, the Sun Golem, the Blood Hydra, The Unnamer.
// The Kiln King's bullets hurt half (#2011): two hearts a fight instead of
// his pack's seven left an average strong build 0 wins in 10 on Normal. At
// half, 13 of 40 (wins 1.9-5.0 min, median 4.1); at three quarters 6 of 40;
// main's bullet speed with full damage 3 of 40. His touch stays one heart.
// Briar Crown's hurt three quarters (#1823): an average strong build won 11
// of 40 at full damage. At three quarters 23 of 40 (15 fights won only there,
// 3 only at full, p = 0.008); her bullets at main's speed 14 of 40, no
// different from full (p = 0.65). Her touch stays one heart.
#ifndef BOSS_SHOT_HURT
#define BOSS_SHOT_HURT { 4, 3, 2,  4, 4, 4,  4, 4, 4 }
#endif

#endif

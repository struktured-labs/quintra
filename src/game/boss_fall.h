#ifndef QUINTRA_BOSS_FALL_H
#define QUINTRA_BOSS_FALL_H
// What every Colossus leaves behind when it dies: nothing that hurts.
// combat_defeat_enemy calls it once, after the boss's own fall and with the boss
// already out of the table; test_boss_falls_clean.py kills all ten.
#include <gb/gb.h>

// The omen, the floor patches and their flag, a curtain or stream still owed,
// and the adds. The shots are boss_clear_hostile_projectiles', called beside it.
void boss_fall_clear(void) BANKED;

#endif

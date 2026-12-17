#ifndef QUINTRA_LARGE_BOSS_H
#define QUINTRA_LARGE_BOSS_H
#include "game/entity.h"
extern u8 large_boss_index;
void large_boss_load(u8 stage) BANKED;
void large_boss_pose_b_load(u8 stage) BANKED;
void large_boss_reset(void) BANKED;
u8 large_boss_draw(u8 oam) BANKED;
// The body grid large_boss_draw placed this build: first OAM slot, top OAM
// y and rows. Read only by tests (test_oam_line_cap) since oam_cap's row
// walk gave way to the every-line pass (#1145).
extern u8 large_boss_oam_base, large_boss_oam_y, large_boss_oam_rows;
#endif

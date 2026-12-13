#ifndef QUINTRA_LARGE_BOSS_H
#define QUINTRA_LARGE_BOSS_H
#include "game/entity.h"
extern u8 large_boss_index;
void large_boss_load(u8 stage) BANKED;
void large_boss_pose_b_load(u8 stage) BANKED;
void large_boss_reset(void) BANKED;
u8 large_boss_draw(u8 oam) BANKED;
// The body grid large_boss_draw placed this build, for oam_cap (#1028):
// first OAM slot, top OAM y, cells across and rows. live is 1 from the
// draw until oam_cap_apply consumes it.
extern u8 large_boss_oam_live, large_boss_oam_base, large_boss_oam_y;
extern u8 large_boss_oam_w, large_boss_oam_rows;
#endif

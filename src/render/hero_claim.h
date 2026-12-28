#ifndef QUINTRA_RENDER_HERO_CLAIM_H
#define QUINTRA_RENDER_HERO_CLAIM_H
#include <gb/gb.h>
// The hero's front view with both arms up, over its native idle slot (what
// hero_pose draws while room_major_reward_pending is set). The room's reload
// after the reward's words puts the idle view back.
void hero_claim_load(void) BANKED;
#endif

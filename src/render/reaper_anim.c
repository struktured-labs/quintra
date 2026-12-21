#pragma bank 15
// Shadow Keep's Reaper: which of its six frames is on screen.
//
// The fight is untouched. This only reads the timers the boss already runs
// on (teleport countdown in vx, volley countdown in ai_data[1], link clock)
// and picks a picture for them:
//
//   rest   0  default; colossus_draw.c sways its hem and bobs it
//   raise  1  link warning   (phase clock 96..127 below half health)
//   link   2  linked window  (phase clock 128..223 below half health)
//   cast   3  the eight ticks before a volley, held through the burst, and
//             the Death Sweep charge
//   fold   4  teleport tell, first half; arrival, second half
//   wisp   5  teleport tell, second half; arrival, first half
//
// The teleport countdown is 84 ticks. The tell is its last 16 and the
// arrival the first 12 of the next one, so the cycle is no longer.

#include <gb/gb.h>

#include "core/types.h"
#include "game/boss_phase.h"
#include "game/entity.h"
#include "render/reaper_anim.h"
#include "game/duskharrow.h"

void reaper_pose_load(u8 pose) BANKED;
void reaper_narrow_load(u8 pose) BANKED;

void reaper_anim_tick(const entity_t *e) {
    u8 pose = REAPER_POSE_REST;
    u8 wait = (u8)e->vx;
    // boss_phase_tick calls this before it advances the clock; the link
    // windows are defined on the advanced value.
    u8 clock = (u8)(boss_phase_clock + 1);
    // The Death Sweep charge freezes the teleport and volley countdowns.
    u8 charging = e->ai_data[3] & 0x40;

    if (e->x_pad) {
        // Phase-change stagger: every timer is held, so hold the rest pose.
    } else if (!charging && wait && wait <= REAPER_TELL_TICKS) {
        pose = wait > (REAPER_TELL_TICKS >> 1)
            ? REAPER_POSE_FOLD : REAPER_POSE_WISP;
    } else if (!charging && wait > REAPER_WARP_TICKS - REAPER_ARRIVE_TICKS) {
        pose = wait > REAPER_WARP_TICKS - (REAPER_ARRIVE_TICKS >> 1)
            ? REAPER_POSE_WISP : REAPER_POSE_FOLD;
    } else if (boss_act && clock >= 128 && clock < 224) {
        pose = REAPER_POSE_LINK;
    } else if (boss_act && clock >= 96 && clock < 128) {
        pose = REAPER_POSE_RAISE;
    } else if (charging || e->ai_data[1] <= REAPER_CAST_TICKS) {
        pose = REAPER_POSE_CAST;
    }
    // #1582: the Harvest picks its own (fold, wisp, raise, cast).
    if (dusk_pose != 0xFF) pose = dusk_pose;
    // Nearly every tick keeps its picture; only a change pays a banked call.
    if (pose == reaper_loaded) return;
    if (pose >= REAPER_POSE_FOLD) reaper_narrow_load(pose);
    else reaper_pose_load(pose);
}

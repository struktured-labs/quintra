#ifndef QUINTRA_REAPER_ANIM_H
#define QUINTRA_REAPER_ANIM_H

#include "core/types.h"
#include "game/entity.h"

#define REAPER_POSE_REST   0
#define REAPER_POSE_RAISE  1
#define REAPER_POSE_LINK   2
#define REAPER_POSE_CAST   3
#define REAPER_POSE_FOLD   4
#define REAPER_POSE_WISP   5

// enemy_boss_motion.c reloads the Reaper's teleport countdown with this.
#define REAPER_WARP_TICKS    84
// Last ticks of the countdown shown as fold then wisp, half each.
#define REAPER_TELL_TICKS    16
// First ticks of the next countdown shown as wisp then fold, half each.
#define REAPER_ARRIVE_TICKS  12
// Volley countdown values at or below this show the cast frame.
#define REAPER_CAST_TICKS    8

// Pose whose tiles are in bank-1 OBJ 40..59 (render/reaper_gen.c, the tall
// 32x40 body, #1306). Below
// REAPER_POSE_FOLD the body is standing and the draw may sway its hem.
extern u8 reaper_loaded;

// Once per boss tick, before the phase clock advances. Not BANKED: it lives
// in boss_phase.c's bank and is called only from there, so the per-tick
// call skips the banking trampoline. Move both files together.
void reaper_anim_tick(const entity_t *e);

#endif

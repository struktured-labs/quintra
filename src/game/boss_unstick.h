// Shared movement for the trap mini-bosses: a chase step that slides along
// walls, and a watchdog that moves a pinned body out (#2096).
#ifndef QUINTRA_GAME_BOSS_UNSTICK_H
#define QUINTRA_GAME_BOSS_UNSTICK_H

#include "core/types.h"
#include "game/entity.h"

// One 1px step toward the hero. When the way is shut it slides along the
// wall, keeps that side for up to 64 px until the way opens, and tries the
// other side when the first is shut too. Does nothing within `keep` px
// (the sum of the two axes); keep 0 always steps. 1 when it moved.
u8 boss_close_in(entity_t *e, u8 keep) BANKED;

// Once an update, from the two movers only (enemy_return_variant and
// stage_reaper_update), so the every-body hot path in enemy_update is not
// touched: a no-op unless e is the room's hunt target or a return elite
// that the return variants move. A body that stays within
// 8 px for UNSTICK_TICKS of its stalk phase (pinned), or that is short of
// the hero (58 px for variant 1, which circles at 56; 24 for the chasers)
// without getting 8 px nearer for UNSTICK_PROGRESS of them (pacing in a
// cup that opens away from the hero),
// shows a warning puff on an open floor tile near the hero for
// UNSTICK_WARN ticks, then blinks there. The tell, cast, volley and rest
// phases pause both counts.
void boss_unstick_tick(entity_t *e) BANKED;

#define UNSTICK_TICKS    40
#define UNSTICK_PROGRESS 160
#define UNSTICK_WARN     16

// Read by scripts/test_boss_unstick.py.
extern u8 boss_unstick_blinks;

#endif

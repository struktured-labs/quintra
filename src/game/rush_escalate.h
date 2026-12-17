// Boss Rush escalation for the late fights: rallies that ward the boss
// while its minions live, and telegraphed attacks that close parts of the
// arena (Serpent Fang Strike, Sun Golem Solar Grid, The Unnamer's
// Unmaking). Runs only while a rush is live; the campaign is unchanged.
#ifndef QUINTRA_GAME_RUSH_ESCALATE_H
#define QUINTRA_GAME_RUSH_ESCALATE_H

#include <gb/gb.h>

#include "core/types.h"
#include "game/entity.h"
#include "game/spawn_reach.h"

// The escalation's whole state: RUSH_ESC_BYTES of borrowed scratch
// (SCRATCH_RUSH_ESC, spawn_reach.h), cleared on a Rush fight's first tick.
// Outside a Rush fight the bytes are other rooms' state, so read these only
// behind rush_active. Offsets are pinned by scripts/test_rush_escalation.py.
#define RUSH_ESC_BYTES 12
// Entity slot + 1 of the warded boss, 0 when no ward is up. Player shots
// that hit this slot clink and do no damage (combat_shot_hit.c).
#define rush_ward_slot1 (SCRATCH_RUSH_ESC[0])
// Read by scripts/test_rush_escalation.py: the attack timeline (0 = idle)
// and the floor closer's stage (Serpent: strikes left).
#define rush_esc_atk_t  (SCRATCH_RUSH_ESC[7])
#define rush_zone_stage (SCRATCH_RUSH_ESC[10])

// Called from boss_tick for a giant while rush_active. Returns 1 when it
// owns this frame (rally roar, Fang Strike), so the caller returns.
u8 rush_esc_tick(entity_t *e) BANKED;

#endif

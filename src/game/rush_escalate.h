// Boss Rush escalation for the late fights: rallies that ward the boss
// while its minions live, and telegraphed attacks that close parts of the
// arena (Serpent Fang Strike, Sun Golem Solar Grid, The Unnamer's
// Unmaking). Runs only while a rush is live; the campaign is unchanged.
#ifndef QUINTRA_GAME_RUSH_ESCALATE_H
#define QUINTRA_GAME_RUSH_ESCALATE_H

#include <gb/gb.h>

#include "core/types.h"
#include "game/entity.h"

// Entity slot + 1 of the warded boss, 0 when no ward is up. Player shots
// that hit this slot clink and do no damage (combat_shot_hit.c).
extern u8 rush_ward_slot1;
// Read by scripts/test_rush_escalation.py: the attack timeline (0 = idle)
// and the floor closer's stage (Serpent: strikes left).
extern u8 rush_esc_atk_t;
extern u8 rush_zone_stage;

// Called from boss_tick for a giant while rush_active. Returns 1 when it
// owns this frame (rally roar, Fang Strike), so the caller returns.
u8 rush_esc_tick(entity_t *e) BANKED;

#endif

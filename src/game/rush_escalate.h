// Boss Rush escalation for the late fights: rallies that ward the boss
// while its minions live, and telegraphed attacks that close parts of the
// arena (Serpent Fang Strike, Sun Golem Solar Grid, The Unnamer's
// Unmaking). Runs only while a rush is live; the campaign is unchanged.
#ifndef QUINTRA_GAME_RUSH_ESCALATE_H
#define QUINTRA_GAME_RUSH_ESCALATE_H

#include <gb/gb.h>

#include "core/types.h"
#include "game/entity.h"

// The escalation's whole state, cleared on a Rush fight's first tick, so
// read it only behind rush_active. It has its own WRAM: it used to borrow
// the BFS queue's bytes 614..625, which the Doom Strike (boss_doom.h) also
// uses in the same fight. Offsets are pinned by
// scripts/test_rush_escalation.py.
#define RUSH_ESC_BYTES 12
extern u8 rush_esc_state[RUSH_ESC_BYTES];
// Entity slot + 1 of the warded boss, 0 when no ward is up. Player shots
// that hit this slot clink and do no damage (combat_shot_hit.c).
#define rush_ward_slot1 (rush_esc_state[0])
// Read by scripts/test_rush_escalation.py: the attack timeline (0 = idle)
// and the floor closer's stage (Serpent: strikes left).
#define rush_esc_atk_t  (rush_esc_state[7])
#define rush_zone_stage (rush_esc_state[10])

// Called from boss_tick for a giant while rush_active. Returns 1 when it
// owns this frame (rally roar, Fang Strike), so the caller returns.
u8 rush_esc_tick(entity_t *e) BANKED;

#endif

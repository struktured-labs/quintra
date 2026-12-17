#ifndef QUINTRA_BRIAR_CROWN_H
#define QUINTRA_BRIAR_CROWN_H
// Briar Crown (#1467): stage 2's Colossus, the Storm Serpent rebuilt. The
// coil (render/serpent_body.c) is a living thorn hedge and the 12-OBJ head
// is a crown that stays shut, armoured on every player damage path, until
// the hedge is hurt. Design: docs/superpowers/specs/2026-12-17-briar-crown-
// overhaul.md. Code lives in bank 51.
#include <gb/gb.h>
#include "core/types.h"
#include "game/entity.h"

#define BRIAR_SKIN 1
// Every Briar hit (shots, lunge, lash) is 1, as Harkstone's (#1445).
#define BR_HIT 1
// Normal HP is the stage share in procgen.c (240 x 46% = 110). Easy, which
// shares that table, is scaled to about 80 here.
#define BR_EASY_HP_PCT 73

// Ticks the crown stays open.
extern u8 br_bloom;

// Every boss tick, from boss_phase_tick (bank 15), stagger included.
void briar_tick(entity_t *e) BANKED;
// The arena was (re)built: the next tick sets the fight up.
void briar_reset(void) BANKED;
// 1 if body j is Briar Crown's crown and it is shut.
u8 briar_shut(u8 j) BANKED;
// From the shared player damage pipeline (combat_shot_hit.c): a shut crown
// turns shot i away (clank, retired) and returns 1. Spells, the Vortex and
// Max-Will pass their carriers through the same pipeline; each re-arms a
// retired carrier on its next hit.
u8 briar_reject(u8 i, u8 j) BANKED;

#endif

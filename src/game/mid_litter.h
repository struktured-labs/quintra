#ifndef QUINTRA_GAME_MID_LITTER_H
#define QUINTRA_GAME_MID_LITTER_H

#include <gb/gb.h>
#include "core/types.h"

/* Mid-sized litter (docs/superpowers/specs/2026-12-14-mid-sized-litter.md).
   After an ordinary dungeon room is populated, stages 4..9 make sure it
   holds one or two 16x16 bruisers (Orc, Bomber, Warlock) mixed in with the
   small bodies, by turning small plain bodies into them. Head count, RNG
   stream and stage HP/damage bonuses are unchanged. */
void mid_litter_post_spawn(void) BANKED;

/* Mid-sized bodies this pass asks for in an ordinary room of `stage`
   (0-based, already folded by N_STAGES). Exposed for live-ROM tests. */
extern const u8 mid_litter_quota[];

#endif

#ifndef QUINTRA_GAME_PACK_ALPHA_H
#define QUINTRA_GAME_PACK_ALPHA_H

#include <gb/gb.h>
#include "core/types.h"

// Procgen promotes one alpha in every eligible pack of three or more
// (procgen.c, "pack-alpha contract"). Room-setup passes that later remove
// bodies (a Stone secret's cairn footprint, the Rime chamber, new-species
// caps) call this when they removed that alpha: the first ordinary survivor
// inherits it, exactly as procgen's own fallback promotes one, so the pack
// still has one visible leader. Does nothing below three survivors or when
// a leader (alpha or elite) is still present.
void enemy_pack_promote_heir(void) BANKED;

#endif

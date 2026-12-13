#ifndef QUINTRA_GAME_LATTICE_GUARDS_H
#define QUINTRA_GAME_LATTICE_GUARDS_H

#include <gb/gb.h>
#include "core/types.h"

// Sun Lattice rooms only, from new_monsters_post_spawn before the caps run.
// A Brood/Pair/Command pack whose species is a capped or unusable specialist
// becomes an ordinary stage species, so the caps cull nothing (#542).
void lattice_keep_guards(void) BANKED;
// A basilisk in a Sun Lattice room becomes the pack species (or a stage
// filler). Returns 0 when no usable species exists; the caller drops it.
u8 lattice_retheme_basilisk(u8 slot) BANKED;

// Any room: a body past its specialist cap becomes an ordinary stage species
// (#641). Returns 0 when the stage has no filler; the caller drops it.
u8 capped_keep_body(u8 slot) BANKED;
// Procgen's pick through the ordinary stage 1-2 room caps (Facet Ram 2,
// Hornet 6 / Easy 4; #1010, #1025): eid, or the filler a capped body becomes.
// capped_pick(CAPPED_PICK_RESET) starts a room's count.
#define CAPPED_PICK_RESET 0xFF
u8 capped_pick(u8 eid) BANKED;

#endif

#pragma bank 57
// Which puzzle a mission slot holds. Moved out of bank 6, which was 2 bytes
// above its floor (#1834); asked a few times while a room is built.

#include "core/types.h"
#include "game/puzzle.h"
#include "game/run_state.h"

// Per-stage puzzle pool (spec 2.1 + batch-1 addendum). One dungeon-level
// mix picks the Trial (slot 0) and Waystone (slot 1) kinds; the two slots of
// one dungeon never repeat a kind. Stages 1-2 draw from the teaching pool;
// from Stage 3 the slots draw from Sun Lattice, Prism Toggle and Rune
// Sequence, so no late floor is two Sun Lattices (deep-puzzles design,
// "Variety on the main route"). Mirrored by puzzle_slot_kind() in
// scripts/quintra_topology.py.
static const u8 puzzle_pool[3][3] = {
    { PUZZLE_PUSH_SEAL, PUZZLE_RUNE_SEQUENCE, PUZZLE_PRISM_TOGGLE },
    { PUZZLE_RUNE_SEQUENCE, PUZZLE_PRISM_TOGGLE, PUZZLE_PUSH_SEAL },
    { PUZZLE_SUN_LATTICE, PUZZLE_PRISM_TOGGLE, PUZZLE_RUNE_SEQUENCE },
};

u8 puzzle_slot_kind(u8 slot) BANKED {
    u8 bb = run_state.bosses_beaten;
    u8 mix = (u8)run_state.run_seed;
    u8 first;
    mix ^= (u8)(run_state.run_seed >> 8);
    mix ^= (u8)(run_state.run_seed >> 16);
    mix ^= (u8)(run_state.run_seed >> 24);
    mix = (u8)(mix + bb * 51);
    first = (u8)(mix % 3);
    if (slot) first = (u8)((first + 1 + ((mix >> 2) & 1)) % 3);
    return puzzle_pool[(bb < 2) ? bb : 2][first];
}

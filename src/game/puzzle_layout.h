#ifndef QUINTRA_PUZZLE_LAYOUT_H
#define QUINTRA_PUZZLE_LAYOUT_H

#include <gb/gb.h>
#include "core/types.h"

// Seeded placement for fixed puzzle fixtures, kept in a cold bank so the
// hot puzzle banks stay under their layout floor (deep-puzzles design,
// "Where levels repeat").

// Aether Lattice switch row: four plates in a zig-zag, mirrored left-right
// by mix bit 6 and top-bottom by mix bit 7, with body-wide floor aprons.
void rune_row_place(u8 mix) BANKED;

// Rune Sequence court: the plates (3 notes, or 5 for four/five-note
// Waystones) and the roads that join them, mirrored by mir (bit 0 x,
// bit 1 y). Writes count plates to xs/ys and carves the roads.
void seq_court_place(u8 mir, u8 count, u8 *xs, u8 *ys) BANKED;

#endif

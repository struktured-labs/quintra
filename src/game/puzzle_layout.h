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

#endif

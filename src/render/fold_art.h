#ifndef QUINTRA_RENDER_FOLD_ART_H
#define QUINTRA_RENDER_FOLD_ART_H
#include <gb/gb.h>

// The Folding Star's bloom and laser cells: BGT_COLOSSUS_VOID + 0 (ghost)
// and + 1..4 (laser E-W, N-S, vein NW-SE, vein NE-SW), composed over the
// room's floor tile. Loaded when a bloom or laser starts (#1291).
#define FOLD_ART_TILES 5

BANKREF_EXTERN(fold_art_load)
void fold_art_load(void) BANKED;

#endif

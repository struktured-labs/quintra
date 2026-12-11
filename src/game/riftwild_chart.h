#ifndef QUINTRA_RIFTWILD_CHART_H
#define QUINTRA_RIFTWILD_CHART_H
// Riftwild terrain chart (#291): the world Compass shows each visited
// field's real terrain beside its node. A field's terrain exists only while
// the hero stands in it (procgen paints it into the live room arrays), so
// each visit records a three-tile summary in cart SRAM bank 2, keyed by the
// run seed and Riftwild epoch. The Compass then only reads that record.

#include <gb/gb.h>
#include "core/types.h"

#define RIFTWILD_CHART_FIELDS 36
#define RIFTWILD_CHART_CELLS  3   // north half, SW and SE quadrants

// Compass slots the chart borrows for mountain and reed art. These are the
// dungeon Compass's Big Goal tiles, unused on the Riftwild Compass.
#define RIFTWILD_CHART_ART_SLOT 114

void riftwild_chart_record(void) BANKED;      // after riftwild_terrain_apply
void riftwild_chart_load_tiles(void) BANKED;  // world Compass tile atlas
void riftwild_chart_draw(void) BANKED;        // terrain under the node grid

#endif

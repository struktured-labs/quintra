#ifndef QUINTRA_GAME_MAP_CHART_H
#define QUINTRA_GAME_MAP_CHART_H
#include "core/types.h"

// Compass "CHART" tag (#283). Five tiles in a corner of the map screen:
// gold while the current dungeon's map was revealed by a Cartographer's
// Chart, dim while a full Chart is queued for the next dungeon. Dungeon and
// village pages: row 0, columns 0..4. Riftwild page: row 15, columns 0..4.
#define MAP_CHART_TAG_X      0
#define MAP_CHART_TAG_Y      0
#define MAP_CHART_TAG_Y_WILD 15
#define MAP_CHART_PAL_ACTIVE 5 // the Compass gold (shop) palette
#define MAP_CHART_PAL_QUEUED 6 // loaded dim here; unused by the Compass

// 0 none, 1 queued for the next dungeon, 2 active in this dungeon.
u8   map_chart_state(void) BANKED;
// Call after the map atlas is loaded and the screen is cleared.
void map_draw_chart_tag(void) BANKED;

#endif

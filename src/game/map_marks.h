#ifndef QUINTRA_GAME_MAP_MARKS_H
#define QUINTRA_GAME_MAP_MARKS_H
#include "core/types.h"

// Bank 17 helpers so the Compass shop mark does not consume bank 7 headroom.
void map_load_shop_palette(void) BANKED;
void map_draw_dungeon_legend(void) BANKED;
void map_draw_world_legend(void) BANKED;
// Dungeon Compass: rift-well diamonds on rooms 2 and 8, plus the RIFT key.
void map_draw_rift_link(u8 here) BANKED;
u8   map_world_shop_icon(u8 cell, u8 icon) BANKED;
u8   map_town_node_center(u8 is_market, u8 is_here, u8 fallback,
                          u8 cx, u8 cy) BANKED;

#endif

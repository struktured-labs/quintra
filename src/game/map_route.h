#ifndef QUINTRA_GAME_MAP_ROUTE_H
#define QUINTRA_GAME_MAP_ROUTE_H
// The Compass route (#2073): how to reach the !, not only where it is.
//
// map_route_build walks the director's own route (dungeon_director_
// direction_from, Law Lock included) from the hero's room one step at a time
// and keeps it while the rooms are known. It stops at the ! or at the first
// room the hero has not seen: that room is kept as the route's last cell so
// the grid can draw the door toward it (only out of a room the hero stands
// in or has visited, a door the player has seen), and nothing beyond it. So the map
// shows the way through known rooms, points at the right unexplored door when
// the way leaves them, and reveals no room, corridor or edge of the dungeon.
#include "core/types.h"

// Fill route[] (MAX_DUNGEON_CELLS bytes, the caller's) toward goal, the !
// cell (map_goal_cell); route[0] is the hero's room. Returns the cell count:
// 0 with no goal, 1 when the hero stands in the ! room.
u8 map_route_build(u8 goal, u8 *route) BANKED;

#endif

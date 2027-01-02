#pragma bank 61
// The Compass route (#2073). See map_route.h.
#include <gb/gb.h>
#include "core/types.h"
#include "game/dungeon_director.h"
#include "game/law_lock.h"
#include "game/map_route.h"
#include "game/run_state.h"

u8 map_route_build(u8 goal, u8 *route) BANKED {
    u8 size = run_state_dungeon_size();
    u8 here = run_state_dungeon_cell();
    u8 cell = here, n = 0, dir, next;
    u8 waypoint = 0, calls = 0;
    if (goal >= size) return 0;
    route[n++] = here;
    while (cell != goal && n < size) {
        // The director's own next step, so the map agrees with the room's
        // cues and with a Law Lock's gates. Only the hero's room sets the
        // Law waypoint the ! reads; later steps must not move it.
        dir = dungeon_director_direction_from(cell);
        if (!calls++) waypoint = law_lock_waypoint;
        if (dir == DIR_NONE) break;
        next = run_state_dungeon_cell_neighbor(cell, dir);
        if (next == 0xFF) break;
        // The first room not seen ends the route: its door is drawn, and
        // nothing past it, but only from a room the hero has stood in (or
        // stands in), so it is a door the player has seen.
        if (!run_state_dungeon_cell_seen(next)) {
            if (cell == here || run_state_dungeon_cell_visited(cell))
                route[n++] = next;
            break;
        }
        route[n++] = next;
        cell = next;
    }
    if (calls > 1) law_lock_waypoint = waypoint;
    return n;
}

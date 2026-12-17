#pragma bank 42
// Banks 1-31 are full; new files live in bank 32 and up. Bank 42 since
// #1452: bank 40 (oam_cap.c's) had one byte above its emergency floor, and
// these pick-time caps run once a spawn, never in a frame's hot path.
//
// Pick-time species caps for ordinary stage 1-2 rooms (#1010, #1025).

#include <gb/gb.h>
#include "core/types.h"
#include "content.h"
#include "game/dungeon_director.h"
#include "game/lattice_guards.h"
#include "game/room_caps.h"
#include "game/run_state.h"

/* Per-room species caps applied at procgen's pick, in an ordinary stage
   1-2 room (stage 3+ and the Riftwild are unchanged):
     #1010  Facet Ram  2   each draw rolls its own species, so stage 1's
                           room 10 could open with four 30-HP rear-armoured
                           bodies;
     #1025  Hornet     6 (4 on Easy)  stage 1's room 3 opened as 18
                           Hornets (11 on Easy) and the pilot stalled.
   A body past its cap becomes the room's other roster species in a pair or
   command room, so the roster grammar holds. A Hornet brood (11-18
   Hornets) becomes a Hornet pair at the reset, so the capped Hornets become
   its partner and every brood left keeps one species. Otherwise, or when that
   species is at its own cap too, it becomes the stage's ordinary pack
   species, the filler #641's capped_keep_body uses (a Blue Crawler in
   stage 1). The swap follows the same roll, so the RNG stream and the head
   count hold. CAPPED_PICK_RESET starts a room's count. */
static u8 cap_rams, cap_hornets;

/* Takes one slot of eid's cap: 1 if eid may be placed (and is counted). */
static u8 cap_take(u8 eid) {
    if (eid == ENEMY_FACET_RAM) {
        if (cap_rams >= 2) return 0;
        cap_rams++;
    } else if (eid == ENEMY_HORNET) {
        if (cap_hornets >= (u8)(RUN_IS_EASY() ? 4 : 6)) return 0;
        cap_hornets++;
    }
    return 1;
}

u8 capped_pick(u8 eid) BANKED {
    u8 alt;
    if (eid == CAPPED_PICK_RESET) {
        cap_rams = cap_hornets = 0;
        if (room_roster_kind == ROOM_ROSTER_BROOD
            && room_roster_primary == ENEMY_HORNET && !run_state.world_mode)
            room_roster_kind = ROOM_ROSTER_PAIR;
        return eid;
    }
    if (run_state.bosses_beaten >= 2 || run_state.world_mode
        || cap_take(eid)) return eid;
    if (room_roster_kind == ROOM_ROSTER_PAIR
        || room_roster_kind == ROOM_ROSTER_COMMAND) {
        alt = (eid == room_roster_primary)
            ? room_roster_secondary : room_roster_primary;
        if (alt != eid && alt != 0xFF && cap_take(alt)) return alt;
    }
    alt = lattice_filler(eid);
    return alt == 0xFF ? eid : alt;
}

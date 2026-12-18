#pragma bank 48   /* moved out of bank 6, which room_render_cell filled */
#include <gb/gb.h>
#include "core/types.h"
#include "game/room.h"
#include "game/run_state.h"
#include "render/tiles.h"

extern u8 room_district_label_ticks;
extern u8 room_district_label_kind;
extern u8 room_district_label_stage;

void room_show_district_label(u8 kind) BANKED {
    if (kind != room_district_label_kind
        || run_state.bosses_beaten != room_district_label_stage) {
        room_district_label_kind = kind;
        room_district_label_stage = run_state.bosses_beaten;
        room_district_label_ticks = 120; // two-second Zelda-style arrival beat
        tiles_draw_area_label(kind);
    } else {
        // A redraw or a seam within the same district restores ordinary
        // terrain. Do not turn the callout into permanent map signage.
        room_district_label_ticks = 0;
        tiles_stream_wide_row(1, ROOM_BG_MAP_Y(1));
    }
}

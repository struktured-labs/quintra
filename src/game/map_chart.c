#pragma bank 23
// Compass "CHART" tag (#283). A village Chart reveals the whole next
// dungeon, and nothing on screen said why a stage began fully mapped.
// Lives in bank 23 because the Compass banks (7, 17) are near their floors.

#include <gb/gb.h>
#include <gb/cgb.h>

#include "core/types.h"
#include "game/map_chart.h"
#include "game/run_state.h"
#include "render/palette.h"
#include "render/tiles.h"

// The Compass alphabet has no C. Slot 100 is a Compass-only slot that no
// map page draws any more (the retired dim corridor); the room atlas is
// reloaded over it when the Compass closes.
#define BGT_MAP_CHART_C BGT_MAP_PATH_H_DIM

static const u8 chart_c[16] = {
    0x3C,0x3C, 0x42,0x42, 0x40,0x40, 0x40,0x40,
    0x40,0x40, 0x42,0x42, 0x3C,0x3C, 0x00,0x00
};

static const u16 chart_pal_queued[4] = {
    BGR555(1,3,2), BGR555(5,6,3), BGR555(9,10,5), BGR555(15,15,8)
};

u8 map_chart_state(void) BANKED {
    if (!run_state.world_mode
        && !RUN_ROOM_IS_TOWN(run_state.room_counter)
        && (run_state.chart_flags & RUN_CHART_ACTIVE_BIT)) return 2;
    if ((run_state.next_dungeon_reveal & run_state.next_dungeon_reveal_hi
            & run_state.next_dungeon_reveal_xhi) == 0xFF
        && run_state.next_dungeon_reveal_xxhi == 0x3F) return 1;
    return 0;
}

void map_draw_chart_tag(void) BANKED {
    static const u8 word[5] = {
        BGT_MAP_CHART_C, BGT_MAP_LABEL_H, BGT_AREA_A,
        BGT_MAP_LABEL_R, BGT_MAP_LABEL_T
    };
    u8 attrs[5];
    u8 state = map_chart_state();
    u8 y = run_state.world_mode ? MAP_CHART_TAG_Y_WILD : MAP_CHART_TAG_Y;
    u8 i;
    if (!state) return;
    for (i = 0; i < 5; ++i)
        attrs[i] = (state == 2) ? MAP_CHART_PAL_ACTIVE : MAP_CHART_PAL_QUEUED;
    VBK_REG = 0;
    set_bkg_data(BGT_MAP_CHART_C, 1, chart_c);
    if (state == 1) palette_bg_load(MAP_CHART_PAL_QUEUED, chart_pal_queued);
    set_bkg_tiles(MAP_CHART_TAG_X, y, 5, 1, word);
    VBK_REG = 1;
    set_bkg_tiles(MAP_CHART_TAG_X, y, 5, 1, attrs);
    VBK_REG = 0;
}

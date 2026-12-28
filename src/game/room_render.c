#pragma bank 6

#include <gb/gb.h>

#include "core/types.h"
#include "game/bark.h"
#include "game/dungeon_director.h"
#include "game/procgen.h"
#include "game/law_lock.h"
#include "game/puzzle.h"
#include "game/sun_lattice.h"
#include "game/enemy_ai.h"
#include "game/cinder_big.h"
#include "game/room.h"
#include "game/run_state.h"
#include "game/town_layout.h"
#include "render/tiles.h"
#include "render/gate_boulder.h"
#include "game/golem_huge.h"
#include "game/kiln.h"

u8 room_district_label_ticks;
u8 room_district_label_kind;
u8 room_district_label_stage;
u8 room_label_phase;
u8 room_pending_directive;

static void paint_directive(u8 kind) {
    // Unlike a district name, a directive is a new first-visit event even if
    // the previous room happened to roll the same verb. Always replay its
    // compact arrival card, then let the ordinary row restore erase it.
    room_label_phase = 2;
    room_pending_directive = 0;
    room_district_label_ticks = 90;
    tiles_draw_area_label(kind);
}

static void hold_static_sign(void) {
    room_district_label_ticks = 0;
    room_label_phase = 0;
    room_pending_directive = 0;
    // Leaving the dungeon must not suppress the next GATE or LOWER card.
    room_district_label_kind = 0xFF;
}

static u8 arrival_directive(void) {
    if (room_encounter_kind == ENCOUNTER_HUNT)
        return (u8)(run_state.bosses_beaten % 3 == 0 ? 15
            : run_state.bosses_beaten % 3 == 1 ? 18 : 19);
    if (room_return_echo_kind == 4) return 12;
    if (room_return_echo_kind) return 14;
    if (!run_state.world_mode
        && run_state_dungeon_local() == run_state_dungeon_cache_cell()
        && !(run_state.dungeon_phase & RUN_FARFOLD_CACHE_BIT))
        return 20;
    if (room_encounter_kind == ENCOUNTER_STAGE_EVENT) return 14;
    if (room_encounter_kind != ENCOUNTER_SKIRMISH)
        return (u8)(9 + room_encounter_kind);
    return 0;
}

static void present_labels(void) {
    u8 directive;
    u8 district = 0;
    // A colossus arena paints its attack on the same BG map. A district
    // card, and the row restore that clears it, erase that overlay. So does
    // the end of a card the room before still had up: it goes here, or its
    // restore cut the top row out of a dead Hydra's wreck.
    if (procgen_current_room_is_boss) {
        room_district_label_ticks = 0;
        room_label_phase = 0;
        room_pending_directive = 0;
        return;
    }
    if (RUN_IN_RIFT_DEN()) return;
    if (run_state.world_mode) {
        // #739: a field wider or taller than the screen pans, and a sign
        // painted in world space then reads as a stray "ILD" on the grass.
        // There RIFTWILD plays the dungeon's two-second beat in the window
        // (#1011: on row 1 it still slid with a pan). The label kind remembers the field (0x80 | screen,
        // never a district or directive kind), so a redraw of the same
        // field (Pack, map, resume) keeps the plain terrain.
        u8 field = (u8)(0x80 | run_state.world_screen);
        if (room_world_width > ROOM_VIEW_W_PX
            || room_world_height > ROOM_VIEW_H_PX) {
            room_label_phase = 0;
            room_pending_directive = 0;
            if (room_district_label_kind == field) return;
            room_district_label_kind = field;
            room_district_label_ticks = 120;
            // #1011: pinned to the screen in the bark strip, not painted
            // on world row 1 where a pan inside the beat slid it.
            bark_area_card(RUN_RIFTWILD_IS_HOLLOW());
            return;
        }
        hold_static_sign();
        tiles_draw_area_label(RUN_RIFTWILD_IS_HOLLOW() ? 17 : 1);
        return;
    }
    if (RUN_ROOM_IS_TOWN(run_state.room_counter)) {
        hold_static_sign();
        town_draw_area_label();   // #1533, #1534
        return;
    }
    directive = arrival_directive();
    if (procgen_current_room_is_large)
        district = (u8)(5 + run_state_dungeon_local() / DUNGEON_GRID_W);
    if (district && (district != room_district_label_kind
            || run_state.bosses_beaten != room_district_label_stage)) {
        room_district_label_kind = district;
        room_district_label_stage = run_state.bosses_beaten;
        room_pending_directive = directive;
        room_label_phase = 1;
        // District first, and only briefly when a directive follows it.
        room_district_label_ticks = directive ? 45 : 120;
        tiles_draw_area_label(district);
        return;
    }
    if (directive) {
        paint_directive(directive);
        return;
    }
    room_label_phase = 0;
    room_pending_directive = 0;
    if (room_district_label_ticks) {
        room_district_label_ticks = 0;
        tiles_stream_wide_row(1, ROOM_BG_MAP_Y(1));
    }
}

void room_present_arrival_labels(void) BANKED {
    present_labels();
}

static u8 render_attr(u8 x, u8 y, u8 tile) {
    {
        u8 fixture = PUZZLE_ATTR_OVERRIDE(x, y, tile);
        if (fixture != 0xFF) return fixture;
    }
    {
        u8 gate = LAW_LOCK_ATTR_OVERRIDE(x, y, tile);
        if (gate != 0xFF) return gate;
    }
    if (room_puzzle_kind == PUZZLE_PHASE_GATE
        && y == room_puzzle_visual_y && x >= 4 && x < ROOM_W - 4)
        return (run_state.dungeon_phase & room_puzzle_phase_bit)
            ? BGPAL_CRYSTAL : BGPAL_CRACK;
    switch (tile) {
        case BGT_GATE_BOULDER:
            return gate_boulder_attr;
        case BGT_WALL:
        case BGT_WALL_BOMB:
        case BGT_ARROW_TRAP:
        case BGT_PILLAR:
        case BGT_ROOF:
        case BGT_FENCE:
        case BGT_TREE:
        case BGT_WILD_STONE:
        case BGT_WILD_MOUNTAIN:
        case BGT_WILD_REEDS:
        case BGT_GATE_THORNS:
        case BGT_GATE_VENT:
        case BGT_BLOCK:
        case BGT_BLOCK_TR:
        case BGT_BLOCK_BL:
        case BGT_BLOCK_BR:
        case BGT_COLOSSUS_SCALE:
        case BGT_COLOSSUS_EDGE_L:
        case BGT_COLOSSUS_EDGE_R:
        case BGT_COLOSSUS_HORN:
            return BGPAL_WALL;
        case BGT_WALL_CRACK:
        case BGT_SPIKES:
        case BGT_BOSS_GATE_L:
        case BGT_BOSS_GATE_R:
        case BGT_BOSS_GATE_TOP:
        case BGT_BOSS_GATE_BOTTOM:
        case BGT_COLOSSUS_EYE:
        case BGT_COLOSSUS_FANG:
            return BGPAL_CRACK;
        case BGT_POT:
        case BGT_SWITCH:
        case BGT_SWITCH_PRESSED:
        case BGT_WILD_STUMP:
        case BGT_WILD_SAND:
            return BGPAL_DOOR;
        case BGT_CRYSTAL:
        case BGT_PORTAL:
        case BGT_WILD_FLOWER:
        case BGT_WILD_WATER:
        case BGT_WILD_SNOW:
        case BGT_GATE_WATER:
        case BGT_GATE_CHASM:
        case BGT_COLOSSUS_VOID:
        case BGT_COLOSSUS_RUNE:
        case BGT_COLOSSUS_MAW:
            return BGPAL_CRYSTAL;
        case BGT_WILD_HOLE:
            return BGPAL_CRACK;
        case BGT_WILD_MUD:
            return BGPAL_FLOOR;
        case BGT_DOOR_LOCKED:
            return BGPAL_CRACK;
        case BGT_DIAL:
        case BGT_DIAL + 1:
        case BGT_DIAL + 2:
        case BGT_DIAL + 3:
            return BGA_DIAL;
        case BGT_SPAWN_LIVE:
            return BGA_SPAWN_LIVE;
        case BGT_SPAWN_DORMANT:
            return BGA_SPAWN_DORMANT;
        case BGT_DOOR:
            if ((y == 0 && room_objective_dir == DIR_N)
                || (x == ROOM_W - 1 && room_objective_dir == DIR_E)
                || (y == ROOM_H - 1 && room_objective_dir == DIR_S)
                || (x == 0 && room_objective_dir == DIR_W))
                return BGPAL_CRYSTAL;
            return BGPAL_DOOR;
        default:
            if (tile == HUD_COIN
                || (tile >= HUD_DIGIT_0 && tile <= HUD_DIGIT_0 + 9))
                return BGPAL_CRACK;
            return BGPAL_FLOOR;
    }
}

static u8 compact_door_locked(u8 x, u8 y) {
    u8 dir = DIR_NONE;
    u8 neighbor;
    // An opened vault mouth stays a door. Redraws must not bar it.
    if ((x == secret_door_x && y == secret_door_y)
        || (x == secret_door_x2 && y == secret_door_y2)) return 0;
    if (!(room_combat_sealed || room_puzzle_locked)) return 0;
    if (y == 0) dir = DIR_N;
    else if (x == ROOM_W - 1) dir = DIR_E;
    else if (y == ROOM_H - 1) dir = DIR_S;
    else if (x == 0) dir = DIR_W;
    if (dir == DIR_NONE) return 0;
    if (room_encounter_kind != ENCOUNTER_HUNT
        && run_state.entered_from != DIR_NONE
        && dir == (u8)((run_state.entered_from + 2) & 3)) return 0;
    if (!run_state.world_mode) {
        neighbor = run_state_dungeon_neighbor(dir);
        if (neighbor != 0xFF) {
            u8 local = (u8)(neighbor
                - run_state_stage_start(run_state.bosses_beaten));
            if (run_state_dungeon_cell_seen(local)) return 0;
        }
    }
    return 1;
}

// One cell of the compact 20x17 map as room_draw_tilemap draws it: the map's
// tile (a locked door's when the door is shut) and render_attr's attribute.
// room_floor_cell (room_cell.c) is the entry point; it adds the wide arena's
// far chamber, which room_tilemap does not hold.
void room_render_cell(u8 x, u8 y, u8 *tile, u8 *attr) BANKED {
    u8 t = room_tilemap[y][x];
    if (t == BGT_DOOR && compact_door_locked(x, y)) t = BGT_DOOR_LOCKED;
    *tile = t;
    *attr = render_attr(x, y, t);
}

void room_draw_tilemap(void) BANKED {
    u8 x, y;
    u8 attr_row[ROOM_W];
    u8 tile_row[ROOM_W];
    u8 horizontal_boss = (procgen_current_room_is_boss
        && room_world_width > ROOM_VIEW_W_PX
        && room_world_height == ROOM_VIEW_H_PX) ? 1 : 0;
    if ((room_world_width > ROOM_VIEW_W_PX
            || room_world_height > ROOM_VIEW_H_PX)
        && !horizontal_boss) {
        // The full renderer owns all 32 physical rows because a continuous
        // seam may rotate logical tile (0,0) away from hardware map (0,0).
        tiles_prepare_wide_field();
    } else {
        // A horizontal Colossus arena deliberately retains the compact
        // 17-row ABI. Render its western 20 columns normally, then the
        // specialist pass below authors columns 20..28. Previously only the
        // first boss used the far chamber and its western projection could
        // inherit the sanctuary's stale BG tiles.
        for (y = 0; y < ROOM_H; ++y) {
            for (x = 0; x < ROOM_W; ++x) {
                u8 tile = room_tilemap[y][x];
                tile_row[x] = (tile == BGT_DOOR
                    && compact_door_locked(x, y))
                    ? BGT_DOOR_LOCKED : tile;
            }
            VBK_REG = 0;
            set_bkg_tiles(0, y, ROOM_W, 1, tile_row);
            for (x = 0; x < ROOM_W; ++x)
                attr_row[x] = render_attr(x, y, tile_row[x]);
            VBK_REG = 1;
            set_bkg_tiles(0, y, ROOM_W, 1, attr_row);
        }
    }
    tiles_draw_boss_cue(run_state.entered_from);
    if (procgen_current_room_is_boss && room_world_width > ROOM_VIEW_W_PX)
        tiles_prepare_crystal_wide_arena();
    else if (procgen_current_room_is_boss)
        tiles_prepare_colossal_edges();
    if (room_puzzle_kind == PUZZLE_SUN_LATTICE) sun_lattice_paint_all();
    if (cinder_pack_active) cinder_fire_repaint();
    kiln_repaint();   // the Kiln King, or its wreck, over the pools (#1480)
    golem_huge_stamp();
    VBK_REG = 0;
    present_labels();
}

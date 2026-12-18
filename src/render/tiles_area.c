#pragma bank 11
#include <gb/gb.h>
#include <gb/cgb.h>
#include <string.h>

#include "game/dungeon_director.h"
#include "game/room.h"
#include "game/law_lock.h"
#include "game/puzzle.h"
#include "game/procgen.h"
#include "game/run_state.h"
#include "game/trap_hazards.h"
#include "game/trap_sink.h"
#include "render/tiles.h"
#include "render/gate_boulder.h"
#include "game/riftwild_setpiece.h"
#include "render/riftwild_art.h"

// Compact all-caps outdoor signage. Every lit pixel uses colour 3 so the
// labels remain crisp in the amber door palette against grass and paths.
// Letters are intentionally loaded into combat-unused BG slots 76..92.
static const u8 area_letters[17][16] = {
    // R
    { 0x7C,0x7C, 0x42,0x42, 0x42,0x42, 0x7C,0x7C,
      0x48,0x48, 0x44,0x44, 0x42,0x42, 0x00,0x00 },
    // I
    { 0x7E,0x7E, 0x18,0x18, 0x18,0x18, 0x18,0x18,
      0x18,0x18, 0x18,0x18, 0x7E,0x7E, 0x00,0x00 },
    // F
    { 0x7E,0x7E, 0x40,0x40, 0x40,0x40, 0x7C,0x7C,
      0x40,0x40, 0x40,0x40, 0x40,0x40, 0x00,0x00 },
    // T
    { 0x7E,0x7E, 0x18,0x18, 0x18,0x18, 0x18,0x18,
      0x18,0x18, 0x18,0x18, 0x18,0x18, 0x00,0x00 },
    // W
    { 0x42,0x42, 0x42,0x42, 0x42,0x42, 0x42,0x42,
      0x5A,0x5A, 0x66,0x66, 0x42,0x42, 0x00,0x00 },
    // L
    { 0x40,0x40, 0x40,0x40, 0x40,0x40, 0x40,0x40,
      0x40,0x40, 0x40,0x40, 0x7E,0x7E, 0x00,0x00 },
    // D
    { 0x78,0x78, 0x44,0x44, 0x42,0x42, 0x42,0x42,
      0x42,0x42, 0x44,0x44, 0x78,0x78, 0x00,0x00 },
    // V
    { 0x42,0x42, 0x42,0x42, 0x42,0x42, 0x42,0x42,
      0x24,0x24, 0x24,0x24, 0x18,0x18, 0x00,0x00 },
    // A
    { 0x18,0x18, 0x24,0x24, 0x42,0x42, 0x7E,0x7E,
      0x42,0x42, 0x42,0x42, 0x42,0x42, 0x00,0x00 },
    // G
    { 0x3C,0x3C, 0x42,0x42, 0x40,0x40, 0x4E,0x4E,
      0x42,0x42, 0x42,0x42, 0x3C,0x3C, 0x00,0x00 },
    // E
    { 0x7E,0x7E, 0x40,0x40, 0x40,0x40, 0x7C,0x7C,
      0x40,0x40, 0x40,0x40, 0x7E,0x7E, 0x00,0x00 },
    // M
    { 0x42,0x42, 0x66,0x66, 0x5A,0x5A, 0x5A,0x5A,
      0x42,0x42, 0x42,0x42, 0x42,0x42, 0x00,0x00 },
    // K
    { 0x42,0x42, 0x44,0x44, 0x48,0x48, 0x70,0x70,
      0x48,0x48, 0x44,0x44, 0x42,0x42, 0x00,0x00 },
    // O
    { 0x3C,0x3C, 0x42,0x42, 0x42,0x42, 0x42,0x42,
      0x42,0x42, 0x42,0x42, 0x3C,0x3C, 0x00,0x00 },
    // P
    { 0x7C,0x7C, 0x42,0x42, 0x42,0x42, 0x7C,0x7C,
      0x40,0x40, 0x40,0x40, 0x40,0x40, 0x00,0x00 },
    // N
    { 0x42,0x42, 0x62,0x62, 0x52,0x52, 0x4A,0x4A,
      0x46,0x46, 0x42,0x42, 0x42,0x42, 0x00,0x00 },
    // H
    { 0x42,0x42, 0x42,0x42, 0x42,0x42, 0x7E,0x7E,
      0x42,0x42, 0x42,0x42, 0x42,0x42, 0x00,0x00 },
};

void tiles_load_area_labels(void) BANKED {
    set_bkg_data(BGT_AREA_R, 17, area_letters[0]);
}

// Indoor palette per tile id once the puzzle and law-lock overrides are
// handled (BGPAL_FLOOR is 0, so unlisted ids read as floor). A door's
// palette depends on the cell, so its 0xFF sends it to wide_attr. One lookup
// replaces a 25-compare chain that cost a wide room's full paint ~23
// frames of black (#1071).
static const u8 indoor_attr_lut[256] = {
    [HUD_COIN] = BGPAL_CRACK,
    [HUD_DIGIT_0] = BGPAL_CRACK, [HUD_DIGIT_0 + 1] = BGPAL_CRACK,
    [HUD_DIGIT_0 + 2] = BGPAL_CRACK, [HUD_DIGIT_0 + 3] = BGPAL_CRACK,
    [HUD_DIGIT_0 + 4] = BGPAL_CRACK, [HUD_DIGIT_0 + 5] = BGPAL_CRACK,
    [HUD_DIGIT_0 + 6] = BGPAL_CRACK, [HUD_DIGIT_0 + 7] = BGPAL_CRACK,
    [HUD_DIGIT_0 + 8] = BGPAL_CRACK, [HUD_DIGIT_0 + 9] = BGPAL_CRACK,
    [BGT_WALL] = BGPAL_WALL, [BGT_WALL_BOMB] = BGPAL_WALL,
    [BGT_ARROW_TRAP] = BGPAL_WALL, [BGT_PILLAR] = BGPAL_WALL,
    [BGT_BLOCK] = BGPAL_WALL, [BGT_BLOCK_TR] = BGPAL_WALL,
    [BGT_BLOCK_BL] = BGPAL_WALL, [BGT_BLOCK_BR] = BGPAL_WALL,
    [BGT_ROOF] = BGPAL_WALL, [BGT_FENCE] = BGPAL_WALL,
    [BGT_TREE] = BGPAL_WALL, [BGT_WILD_STONE] = BGPAL_WALL,
    [BGT_SPIKES] = BGPAL_CRACK, [BGT_WALL_CRACK] = BGPAL_CRACK,
    [BGT_BOSS_GATE_L] = BGPAL_CRACK, [BGT_BOSS_GATE_R] = BGPAL_CRACK,
    [BGT_BOSS_GATE_TOP] = BGPAL_CRACK, [BGT_BOSS_GATE_BOTTOM] = BGPAL_CRACK,
    [BGT_DOOR_LOCKED] = BGPAL_CRACK,
    [BGT_DOOR] = 0xFF,
    [BGT_POT] = BGPAL_DOOR, [BGT_SWITCH] = BGPAL_DOOR,
    [BGT_SWITCH_PRESSED] = BGPAL_DOOR,
    [BGT_CRYSTAL] = BGPAL_CRYSTAL, [BGT_PORTAL] = BGPAL_CRYSTAL,
    [BGT_SPAWN_LIVE] = BGA_SPAWN_LIVE, [BGT_SPAWN_DORMANT] = BGA_SPAWN_DORMANT,
    // Bank-1 pivot-floor rails (#1378); the Riftwild's own ridge and reeds
    // take the outdoor branch of wide_attr instead.
    [BGT_PIVOT_RAIL_H] = BGPAL_WALL | 0x08, [BGT_PIVOT_RAIL_V] = BGPAL_WALL | 0x08,
    // Bank-1 pit quarter; trap_pit_flips adds the 2x2 hole's flips.
    [BGT_PIT] = BGPAL_CRACK | 0x08,
    // Magma swells' glow and molten tiles (trap_magma.c), bank 1.
    [BGT_MAGMA_GLOW] = BGA_MAGMA, [BGT_MAGMA_MOLTEN] = BGA_MAGMA,
    // Drift lane chevrons (trap_drift.c, #1381), bank 1.
    [BGT_DRIFT_H] = BGA_DRIFT, [BGT_DRIFT_V] = BGA_DRIFT,
    // Spike wheel ball and shadow (trap_wheel.c), bank 1.
    [BGT_WHEEL_BALL] = BGA_WHEEL, [BGT_WHEEL_SHADOW] = BGA_WHEEL,
    // Thorn bloom pod and thorns (trap_thorn.c), bank 1.
    [BGT_THORN_POD] = BGA_THORN, [BGT_THORN] = BGA_THORN,
};

static u8 wide_attr(u8 tile, u8 outdoor, u8 x, u8 y) {
    if (outdoor) {
        if (tile == BGT_GATE_WATER || tile == BGT_GATE_CHASM)
            return BGPAL_CRYSTAL;
        if (tile == BGT_GATE_BOULDER) return gate_boulder_attr;
        if (tile == BGT_GATE_THORNS || tile == BGT_GATE_VENT) return BGPAL_WALL;
        return (tile == BGT_TREE || tile == BGT_WILD_STONE
                || tile == BGT_WILD_MOUNTAIN || tile == BGT_WILD_REEDS)
            ? BGPAL_WALL
            : (tile == BGT_WILD_WATER || tile == BGT_WILD_FLOWER
                || tile == BGT_WILD_SNOW)
                ? BGPAL_CRYSTAL
                : (tile == BGT_WILD_HOLE) ? BGPAL_CRACK
                : (tile == BGT_WILD_STUMP || tile == BGT_WILD_SAND
                    || tile == BGT_DOOR)
                    ? BGPAL_DOOR : BGPAL_FLOOR;
    }
    {
        u8 fixture = PUZZLE_ATTR_OVERRIDE(x, y, tile);
        if (fixture != 0xFF) return fixture;
    }
    {
        u8 gate = LAW_LOCK_ATTR_OVERRIDE(x, y, tile);
        if (gate != 0xFF) return gate;
    }
    if (tile == BGT_DOOR) {
        if ((y == 0 && room_objective_dir == DIR_N)
            || (x == ROOM_WIDE_W_TILES - 1
                && room_objective_dir == DIR_E)
            || (y == ROOM_WIDE_H_TILES - 1
                && room_objective_dir == DIR_S)
            || (x == 0 && room_objective_dir == DIR_W))
            return BGPAL_CRYSTAL;
        return BGPAL_DOOR;
    }
    return indoor_attr_lut[tile];
}


static u8 wide_door_locked(u8 x, u8 y) {
    u8 dir = DIR_NONE;
    u8 neighbor;
    // An opened vault mouth stays a door. Camera streams must not bar it.
    if ((x == secret_door_x && y == secret_door_y)
        || (x == secret_door_x2 && y == secret_door_y2)) return 0;
    if (!(room_combat_sealed || room_puzzle_locked)) return 0;
    if (y == 0) dir = DIR_N;
    else if (x == (u8)((room_world_width >> 3) - 1)) dir = DIR_E;
    else if (y == (u8)((room_world_height >> 3) - 1)) dir = DIR_S;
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

static u8 wide_tile(u8 x, u8 y, u8 outdoor) {
    u8 tile;
    if (x >= ROOM_WIDE_W_TILES || y >= ROOM_WIDE_H_TILES)
        return outdoor ? BGT_TREE : BGT_WALL;
    if (y < ROOM_H) {
        tile = (x < ROOM_W) ? room_tilemap[y][x]
            : room_world_extension[y][x - ROOM_W];
    } else tile = room_world_bottom[y - ROOM_H][x];
    if (!outdoor && tile == BGT_DOOR && wide_door_locked(x, y))
        return BGT_DOOR_LOCKED;
    return tile;
}

// Outdoor palette per logical id: the same answers as wide_attr(t, 1, ..),
// as one lookup (BGPAL_FLOOR is 0, so unlisted ids read as floor).
static const u8 outdoor_attr_lut[256] = {
    [BGT_GATE_WATER] = BGPAL_CRYSTAL, [BGT_GATE_CHASM] = BGPAL_CRYSTAL,
    [BGT_GATE_BOULDER] = BGPAL_WALL, [BGT_GATE_THORNS] = BGPAL_WALL,
    [BGT_GATE_VENT] = BGPAL_WALL,
    [BGT_TREE] = BGPAL_WALL, [BGT_WILD_STONE] = BGPAL_WALL,
    [BGT_WILD_MOUNTAIN] = BGPAL_WALL, [BGT_WILD_REEDS] = BGPAL_WALL,
    [BGT_WILD_WATER] = BGPAL_CRYSTAL, [BGT_WILD_FLOWER] = BGPAL_CRYSTAL,
    [BGT_WILD_SNOW] = BGPAL_CRYSTAL,
    [BGT_WILD_HOLE] = BGPAL_CRACK,
    [BGT_WILD_STUMP] = BGPAL_DOOR, [BGT_WILD_SAND] = BGPAL_DOOR,
    [BGT_DOOR] = BGPAL_DOOR,
};

// One logical outdoor line (32 ids) into physical order from `p`, with its
// palettes. Shared by rows and columns.
// attrs[i] = outdoor_attr_lut[tiles[i]] for 32 cells, a gate boulder taking
// gate_boulder_attr (#755: a third of the compiled loop). DE = tiles,
// BC = attrs (sdcccall 1); the counter lives in a pushed stack byte.
static void outdoor_attr_pass(u8 *tiles, u8 *attrs) __naked {
    (void)tiles; (void)attrs;
__asm
    ld a,#32
    push af
10100$:
    ld a,(de)
    cp a,#BGT_GATE_BOULDER
    jr z,10101$
    ld hl,#_outdoor_attr_lut
    add a,l
    ld l,a
    adc a,h
    sub a,l
    ld h,a
    ld a,(hl)
    jr 10102$
10101$:
    ld a,(#_gate_boulder_attr)
10102$:
    ld (bc),a
    inc de
    inc bc
    ldhl sp,#1
    dec (hl)
    jr nz,10100$
    pop af
    ret
__endasm;
}

// The ids are two block copies around the wrap; the palettes are one pass
// over the copied ids (#755: the old per-cell wrap cost 0.19 frame a line).
static void outdoor_emit(const u8 *line, u8 p, u8 *tiles, u8 *attrs) {
    u8 first = (u8)(32 - p);
    memcpy(tiles + p, line, first);
    if (p) memcpy(tiles, line + first, p);
    outdoor_attr_pass(tiles, attrs);
}

// One outdoor (Riftwild) BG row in physical order. Outdoor wide_tile() never
// consults door locks, so a row is a straight copy of the logical arrays plus
// the tree-line overscan; this keeps the field prepare inside the budget it
// had before the bank-1 dress pass was added on top of it.
static void outdoor_row(u8 logical_y, u8 *tiles, u8 *attrs) {
    u8 row[32];
    if (logical_y < ROOM_H) {
        memcpy(row, room_tilemap[logical_y], ROOM_W);
        memcpy(row + ROOM_W, room_world_extension[logical_y],
            ROOM_WIDE_EXT_TILES);
    } else if (logical_y < ROOM_WIDE_H_TILES) {
        memcpy(row, room_world_bottom[logical_y - ROOM_H], ROOM_WIDE_W_TILES);
    } else {
        memset(row, BGT_TREE, ROOM_WIDE_W_TILES);
    }
    row[31] = BGT_TREE;
    outdoor_emit(row, (u8)(room_bg_origin_x & 31), tiles, attrs);
}

// One outdoor (Riftwild) BG column in physical order: outdoor_row turned on
// its side. A seam slide streams one column a frame, and indexing the three
// logical arrays per tile cost two multiplies each (about 0.85 frame per
// column, #755); stepping one pointer per array gives the same tiles.
static void outdoor_column(u8 logical_x, u8 *tiles, u8 *attrs) {
    u8 col[32];
    u8 y = 0;
    memset(col, BGT_TREE, sizeof col);
    if (logical_x < ROOM_WIDE_W_TILES) {
        const u8 *src;
        u8 step;
        if (logical_x < ROOM_W) {
            src = &room_tilemap[0][logical_x];
            step = ROOM_W;
        } else {
            src = &room_world_extension[0][logical_x - ROOM_W];
            step = ROOM_WIDE_EXT_TILES;
        }
        for (; y < ROOM_H; ++y, src += step) col[y] = *src;
        src = &room_world_bottom[0][logical_x];
        for (; y < ROOM_WIDE_H_TILES; ++y, src += ROOM_WIDE_W_TILES)
            col[y] = *src;
    }
    outdoor_emit(col, (u8)(room_bg_origin_y & 31), tiles, attrs);
}

// Render a complete logical 31x31 field plus its deterministic overscan into
// the rotated hardware map. Building each physical row in a 32-byte buffer
// avoids any assumption that GBDK's rectangular writer wraps at map edges.
// Streamed line writes (#755). set_bkg_tiles spent ~370 cycles a byte on a
// whole line, a fifth of a seam line's cost; these are STAT-safe too.
static void write_wide_row(u8 physical_y, u8 *tiles, u8 *attrs) {
    u8 *dst = (u8 *)(0x9800u + ((u16)physical_y << 5));
    VBK_REG = 0;
    vmemcpy(dst, tiles, 32);
    VBK_REG = 1;
    vmemcpy(dst, attrs, 32);
    VBK_REG = 0;
}

// 32 bytes down a BG column (dst in DE, src in BC), each written once STAT
// leaves mode 2/3, as the C loop did (#755: the C store and stride cost
// about as much as the waits).
static void column_bytes(u8 *dst, const u8 *src) __naked {
    (void)dst; (void)src;
__asm
    ld h,d
    ld l,e
    ld e,#32
40000$:
    ldh a,(0x41)
    and a,#STATF_BUSY
    jr nz,40000$
    ld a,(bc)
    ld (hl),a
    inc bc
    ld a,l
    add a,#32
    ld l,a
    jr nc,40010$
    inc h
40010$:
    dec e
    jr nz,40000$
    ret
__endasm;
}

static void write_wide_column(u8 physical_x, u8 *tiles, u8 *attrs) {
    u8 *dst = (u8 *)(0x9800u + physical_x);
    VBK_REG = 0;
    column_bytes(dst, tiles);
    VBK_REG = 1;
    column_bytes(dst, attrs);
    VBK_REG = 0;
}

// One logical indoor row into physical order: wide_tile and wide_attr's
// answers. Per-cell calls made a wide room's full paint cost ~23 frames
// behind the veil (#1071), so the row is built in passes: the tile ids are
// copied straight from the row's arrays, one table lookup gives each
// palette, and only cells whose palette depends on the cell (doors; every
// cell of a puzzle or law-lock room) go through wide_attr.
#define W4 BGT_WALL, BGT_WALL, BGT_WALL, BGT_WALL
static const u8 ir_wall_row[32] = { W4, W4, W4, W4, W4, W4, W4, W4 };
#undef W4

// Copy n ids to physical column px onward, wrapping at 32; returns the next.
static u8 ir_put(u8 *dst, const u8 *src, u8 n, u8 px) {
    u8 room = (u8)(32 - px);
    if (n > room) {
        memcpy(dst + px, src, room);
        memcpy(dst, src + room, (u8)(n - room));
        return (u8)(n - room);
    }
    memcpy(dst + px, src, n);
    return (u8)((px + n) & 31);
}

// A puzzle's override can answer for any cell, so a puzzle room sends every
// cell to wide_attr. The law lock's answers only pillars (its gates) and
// switches (its altar), so a law room without a puzzle sends just those:
// every other tile's wide_attr is its table entry, or 0xFF (a door), which
// goes there anyway. Sending all 1024 cells cost a law court ~15 frames of
// black on entry (#1490).
static void indoor_row(u8 y, u8 *tiles, u8 *attrs) {
    u8 origin = ROOM_BG_MAP_X(0);
    u8 live = PUZZLE_ATTR_LIVE() ? 1 : 0;
    u8 law_pillar = law_lock_gate_dirs ? BGT_PILLAR : BGT_DOOR;
    u8 law_switch = law_lock_has_altar ? BGT_SWITCH : BGT_DOOR;
    u8 px, n;
    const u8 *t;
    u8 *a;
    if (y < ROOM_H) {
        px = ir_put(tiles, room_tilemap[y], ROOM_W, origin);
        px = ir_put(tiles, room_world_extension[y], ROOM_WIDE_EXT_TILES, px);
        ir_put(tiles, ir_wall_row, 32 - ROOM_WIDE_W_TILES, px);
    } else if (y < ROOM_WIDE_H_TILES) {
        px = ir_put(tiles, room_world_bottom[y - ROOM_H], ROOM_WIDE_W_TILES,
            origin);
        ir_put(tiles, ir_wall_row, 32 - ROOM_WIDE_W_TILES, px);
    } else {
        ir_put(tiles, ir_wall_row, 32, origin);
    }
    t = tiles;
    a = attrs;
    n = 32;
    do {
        *a++ = indoor_attr_lut[*t++];
    } while (--n);
    // A law room marks its pillars and switches 0xFF first, so the pass
    // below stays one test a cell in every other room.
    if (law_pillar != law_switch) {
        t = tiles;
        a = attrs;
        n = 32;
        do {
            if (*t == law_pillar || *t == law_switch) *a = 0xFF;
            ++t;
            ++a;
        } while (--n);
    }
    a = attrs;
    for (px = 0; px < 32; ++px, ++a) {
        if (live || *a == 0xFF) {
            u8 x = (u8)((px - origin) & 31);
            u8 tile = tiles[px];
            if (tile == BGT_DOOR && wide_door_locked(x, y))
                tiles[px] = tile = BGT_DOOR_LOCKED;
            *a = wide_attr(tile, 0, x, y);
        }
    }
    if (TRAP_FLOOR_ATTRS_LIVE()) trap_pit_flips(tiles, attrs, y, 0);
}

void tiles_prepare_wide_field(void) BANKED {
    u8 logical_y;
    u8 outdoor = run_state.world_mode;
    u8 tiles[32];
    u8 attrs[32];
    if (!(room_world_height & 0x40)) return;
    if (outdoor) {
        riftwild_art_load();
        // Whole 2x2 tree/crag metatiles, after every terrain writer ran.
        riftwild_meta_scan();
    }
    for (logical_y = 0; logical_y < 32; ++logical_y) {
        u8 physical_y = ROOM_BG_MAP_Y(logical_y);
        if (outdoor) {
            outdoor_row(logical_y, tiles, attrs);
            riftwild_dress_line(tiles, attrs, logical_y, 0,
                room_bg_origin_x);
        } else {
            indoor_row(logical_y, tiles, attrs);
        }
        VBK_REG = 0;
        set_bkg_tiles(0, physical_y, 32, 1, tiles);
        VBK_REG = 1;
        set_bkg_tiles(0, physical_y, 32, 1, attrs);
    }
    VBK_REG = 0;
}

void tiles_stream_wide_column(u8 logical_x, u8 physical_x) BANKED {
    u8 logical_y;
    u8 outdoor = run_state.world_mode;
    u8 tiles[32];
    u8 attrs[32];
    if (outdoor) {
        outdoor_column(logical_x, tiles, attrs);
        riftwild_dress_line(tiles, attrs, logical_x, 1, room_bg_origin_y);
    } else {
        for (logical_y = 0; logical_y < 32; ++logical_y) {
            u8 physical_y = ROOM_BG_MAP_Y(logical_y);
            u8 tile = wide_tile(logical_x, logical_y, outdoor);
            tiles[physical_y] = tile;
            attrs[physical_y] = wide_attr(tile, outdoor,
                logical_x, logical_y);
        }
        if (TRAP_FLOOR_ATTRS_LIVE()) trap_pit_flips(tiles, attrs, logical_x, 1);
    }
    write_wide_column(physical_x, tiles, attrs);
}

static void stream_wide_row(u8 logical_y, u8 physical_y) {
    u8 logical_x;
    u8 outdoor = run_state.world_mode;
    u8 tiles[32];
    u8 attrs[32];
    if (outdoor) {
        outdoor_row(logical_y, tiles, attrs);
        riftwild_dress_line(tiles, attrs, logical_y, 0, room_bg_origin_x);
    } else {
        for (logical_x = 0; logical_x < 32; ++logical_x) {
            u8 physical_x = ROOM_BG_MAP_X(logical_x);
            u8 tile = wide_tile(logical_x, logical_y, outdoor);
            tiles[physical_x] = tile;
            attrs[physical_x] = wide_attr(tile, outdoor,
                logical_x, logical_y);
        }
        if (TRAP_FLOOR_ATTRS_LIVE()) trap_pit_flips(tiles, attrs, logical_y, 0);
    }
    write_wide_row(physical_y, tiles, attrs);
}

static void draw_area_label(u8 kind) {
    static const u8 riftwild[8] = {
        BGT_AREA_R, BGT_AREA_I, BGT_AREA_F, BGT_AREA_T,
        BGT_AREA_W, BGT_AREA_I, BGT_AREA_L, BGT_AREA_D
    };
    static const u8 village[7] = {
        BGT_AREA_V, BGT_AREA_I, BGT_AREA_L, BGT_AREA_L,
        BGT_AREA_A, BGT_AREA_G, BGT_AREA_E
    };
    static const u8 market[6] = {
        BGT_AREA_M, BGT_AREA_A, BGT_AREA_R,
        BGT_AREA_K, BGT_AREA_E, BGT_AREA_T
    };
    static const u8 forge[5] = {
        BGT_AREA_F, BGT_AREA_O, BGT_AREA_R, BGT_AREA_G, BGT_AREA_E
    };
    static const u8 gate[4] = {
        BGT_AREA_G, BGT_AREA_A, BGT_AREA_T, BGT_AREA_E
    };
    static const u8 lower[5] = {
        BGT_AREA_L, BGT_AREA_O, BGT_AREA_W, BGT_AREA_E, BGT_AREA_R
    };
    static const u8 deep[4] = {
        BGT_AREA_D, BGT_AREA_E, BGT_AREA_E, BGT_AREA_P
    };
    static const u8 inner[5] = {
        BGT_AREA_I, BGT_AREA_N, BGT_AREA_N, BGT_AREA_E, BGT_AREA_R
    };
    static const u8 heart[5] = {
        BGT_AREA_H, BGT_AREA_E, BGT_AREA_A, BGT_AREA_R, BGT_AREA_T
    };
    static const u8 trap[4] = {
        BGT_AREA_T, BGT_AREA_R, BGT_AREA_A, BGT_AREA_P
    };
    static const u8 wave[4] = {
        BGT_AREA_W, BGT_AREA_A, BGT_AREA_V, BGT_AREA_E
    };
    static const u8 elite[5] = {
        BGT_AREA_E, BGT_AREA_L, BGT_AREA_I, BGT_AREA_T, BGT_AREA_E
    };
    static const u8 hold[4] = {
        BGT_AREA_H, BGT_AREA_O, BGT_AREA_L, BGT_AREA_D
    };
    static const u8 reaper[6] = {
        BGT_AREA_R, BGT_AREA_E, BGT_AREA_A,
        BGT_AREA_P, BGT_AREA_E, BGT_AREA_R
    };
    static const u8 warden[6] = {
        BGT_AREA_W, BGT_AREA_A, BGT_AREA_R,
        BGT_AREA_D, BGT_AREA_E, BGT_AREA_N
    };
    static const u8 hollow[6] = {
        BGT_AREA_H, BGT_AREA_O, BGT_AREA_L,
        BGT_AREA_L, BGT_AREA_O, BGT_AREA_W
    };
    static const u8 weaver[6] = { BGT_AREA_W, BGT_AREA_E, BGT_AREA_A,
        BGT_AREA_V, BGT_AREA_E, BGT_AREA_R };
    static const u8 maw[3] = { BGT_AREA_M, BGT_AREA_A, BGT_AREA_W };
    static const u8 warded[6] = { BGT_AREA_W, BGT_AREA_A, BGT_AREA_R,
        BGT_AREA_D, BGT_AREA_E, BGT_AREA_D };
    // #1533: the village's six new streets (town_layout.c).
    static const u8 garden[6] = { BGT_AREA_G, BGT_AREA_A, BGT_AREA_R,
        BGT_AREA_D, BGT_AREA_E, BGT_AREA_N };
    static const u8 green[5] = { BGT_AREA_G, BGT_AREA_R, BGT_AREA_E,
        BGT_AREA_E, BGT_AREA_N };
    static const u8 row[3] = { BGT_AREA_R, BGT_AREA_O, BGT_AREA_W };
    static const u8 pond[4] = { BGT_AREA_P, BGT_AREA_O, BGT_AREA_N,
        BGT_AREA_D };
    static const u8 lane[4] = { BGT_AREA_L, BGT_AREA_A, BGT_AREA_N,
        BGT_AREA_E };
    static const u8 meadow[6] = { BGT_AREA_M, BGT_AREA_E, BGT_AREA_A,
        BGT_AREA_D, BGT_AREA_O, BGT_AREA_W };
    static const u8 attrs[8] = {
        BGPAL_DOOR, BGPAL_DOOR, BGPAL_DOOR, BGPAL_DOOR,
        BGPAL_DOOR, BGPAL_DOOR, BGPAL_DOOR, BGPAL_DOOR
    };
    const u8 *letters;
    u8 x, width;
    if (kind == 1) { letters = riftwild; x = 6; width = 8; }
    else if (kind == 2) { letters = village; x = 7; width = 7; }
    else if (kind == 3) { letters = market; x = 7; width = 6; }
    else if (kind == 4) { letters = forge; x = 8; width = 5; }
    else if (kind == 5) { letters = gate; x = 8; width = 4; }
    else if (kind == 6) { letters = lower; x = 8; width = 5; }
    else if (kind == 7) { letters = deep; x = 8; width = 4; }
    else if (kind == 8) { letters = inner; x = 8; width = 5; }
    else if (kind == 9) { letters = heart; x = 8; width = 5; }
    else if (kind == 10) { letters = trap; x = 8; width = 4; }
    else if (kind == 11) { letters = wave; x = 8; width = 4; }
    else if (kind == 12) { letters = elite; x = 8; width = 5; }
    else if (kind == 13) { letters = hold; x = 8; width = 4; }
    else if (kind == 14) { letters = riftwild; x = 8; width = 4; }
    else if (kind == 15) { letters = reaper; x = 7; width = 6; }
    else if (kind == 16) { letters = warden; x = 7; width = 6; }
    else if (kind == 17) { letters = hollow; x = 7; width = 6; }
    else if (kind == 18) { letters = weaver; x = 7; width = 6; }
    else if (kind == 19) { letters = maw; x = 9; width = 3; }
    else if (kind == 20) { letters = warded; x = 7; width = 6; }
    else if (kind == 21) { letters = garden; x = 7; width = 6; }
    else if (kind == 22) { letters = green; x = 8; width = 5; }
    else if (kind == 23) { letters = row; x = 9; width = 3; }
    else if (kind == 24) { letters = pond; x = 8; width = 4; }
    else if (kind == 25) { letters = lane; x = 8; width = 4; }
    else if (kind == 26) { letters = meadow; x = 7; width = 6; }
    else return;
    // A Riftwild field may have crossed several continuous seams. Project the
    // display-only sign through the same logical-to-physical origin instead
    // of writing it into the previous field's canonical top-left.
    if (room_world_width > ROOM_VIEW_W_PX
        || room_world_height > ROOM_VIEW_H_PX) {
        u8 i;
        u8 py = ROOM_BG_MAP_Y(1);
        for (i = 0; i < width; ++i) {
            u8 px = ROOM_BG_MAP_X((u8)(x + i));
            VBK_REG = 0; set_bkg_tiles(px, py, 1, 1, &letters[i]);
            VBK_REG = 1; set_bkg_tiles(px, py, 1, 1, &attrs[i]);
        }
    } else {
        VBK_REG = 0; set_bkg_tiles(x, 1, width, 1, letters);
        VBK_REG = 1; set_bkg_tiles(x, 1, width, 1, attrs);
    }
    VBK_REG = 0;
}

void tiles_stream_wide_row(u8 logical_y, u8 physical_y) BANKED {
    stream_wide_row(logical_y, physical_y);
}

void tiles_draw_area_label(u8 kind) BANKED {
    draw_area_label(kind);
}

void room_finish_arrival_label(void) BANKED {
    // Same bank as the tile writers, so the resident room tick makes one
    // hop. A finish wrapper in the render bank hops again and can corrupt
    // the return on a cold continue.
    if (room_label_phase == 1 && room_pending_directive) {
        u8 kind = room_pending_directive;
        room_label_phase = 2;
        room_pending_directive = 0;
        room_district_label_ticks = 90;
        draw_area_label(kind);
        return;
    }
    room_label_phase = 0;
    room_pending_directive = 0;
    stream_wide_row(1, ROOM_BG_MAP_Y(1));
}

#pragma bank 26
// Riftwild terrain chart (#291). See riftwild_chart.h.
//
// SRAM bank 2 layout (the suspend save owns bank 0, records bank 1):
//   0..2  'Q' 'T' version
//   3..6  run seed            } a mismatch means another run or Riftwild:
//   7     epoch               } the record is wiped before it is reused
//   16..  36 fields x 3 tiles (north half, SW, SE); 0 = not recorded
#include <gb/gb.h>
#include "core/types.h"
#include "game/riftwild_chart.h"
#include "game/room.h"
#include "game/run_state.h"
#include "render/tiles.h"
#include "render/riftwild_art.h"

#define SRAM_BASE     ((volatile u8 *)0xA000)
#define CHART_BANK    2
#define CHART_VERSION 1
#define CHART_DATA    16
#define CHART_BYTES   (RIFTWILD_CHART_FIELDS * RIFTWILD_CHART_CELLS)
// Samples at stride 2 inside the field's border: 7x7 for a quadrant, 14x7
// for the north half. A feature needs six samples in either: a frost
// crown (about 6x3 tiles) fills only one in sixteen of the north half, and
// a share-based bar never charted it (#291 slice 2).
#define CHART_MIN_SAMPLES 6

// No interrupt toggling: record runs inside procgen, whose callers own the
// interrupt state (re-enabling it there broke the region seam's OBJ restore).
// The VBlank handler never touches cart RAM.
static void chart_open(void) {
    ENABLE_RAM_MBC5;
    SWITCH_RAM_MBC5(CHART_BANK);
}

static void chart_close(void) {
    // Leave bank 0 selected, as the suspend save expects.
    SWITCH_RAM_MBC5(0);
    DISABLE_RAM_MBC5;
}

static u8 chart_epoch(void) {
    return (u8)(run_state.bosses_beaten
        | (RUN_RIFTWILD_IS_HOLLOW() ? 0x80 : 0));
}

// SRAM must be open. 1 when the record belongs to this run and Riftwild.
static u8 chart_current(void) {
    const u8 *seed = (const u8 *)&run_state.run_seed;
    u8 i;
    if (SRAM_BASE[0] != 'Q' || SRAM_BASE[1] != 'T'
        || SRAM_BASE[2] != CHART_VERSION) return 0;
    for (i = 0; i < 4; ++i)
        if (SRAM_BASE[3 + i] != seed[i]) return 0;
    return SRAM_BASE[7] == chart_epoch();
}

// The terrain features a chart cell can name. Index + 1, or 0 for open
// ground; ties go to the lower index, so a sinkhole wins only outright.
#define CHART_FEATURES 8
static const u8 chart_features[CHART_FEATURES] = {
    BGT_WILD_WATER, BGT_WILD_MOUNTAIN, BGT_TREE, BGT_WILD_REEDS,
    BGT_WILD_STONE, BGT_WILD_STUMP, BGT_WILD_FLOWER, BGT_WILD_HOLE
};

static u8 feature_slot(u8 t) {
    switch ((u8)(t & 0x7F)) {
    case BGT_WILD_WATER:    return 1;
    case BGT_WILD_MOUNTAIN: return 2;
    case BGT_TREE:          return 3;
    case BGT_WILD_REEDS:    return 4;
    case BGT_WILD_STONE:    return 5;
    case BGT_WILD_STUMP:    return 6;
    case BGT_WILD_FLOWER:   return 7;
    case BGT_WILD_HOLE:     return 8;
    }
    return 0;
}

// The dominant feature of the w x 14 tile area at (x0, y0), or 0. This runs
// on every field load, so rows are walked by pointer: the field is the
// 20x17 room, its 11-wide east strip, and a 31-wide bottom band.
static u8 area_feature(u8 x0, u8 y0, u8 w) {
    u8 count[CHART_FEATURES + 1];
    u8 x, y, i, best, best_n;
    for (i = 0; i <= CHART_FEATURES; ++i) count[i] = 0;
    for (y = y0; y < (u8)(y0 + 14); y += 2) {
        const u8 *row, *ext;
        if (y < ROOM_H) {
            row = room_tilemap[y];
            ext = room_world_extension[y];
        } else {
            row = room_world_bottom[y - ROOM_H];
            ext = row + ROOM_W;
        }
        for (x = x0; x < (u8)(x0 + w); x += 2)
            ++count[feature_slot(x < ROOM_W ? row[x] : ext[(u8)(x - ROOM_W)])];
    }
    best = 0;
    best_n = CHART_MIN_SAMPLES - 1;
    for (i = 1; i <= CHART_FEATURES; ++i)
        if (count[i] > best_n) {
            best_n = count[i];
            best = chart_features[i - 1];
        }
    return best;
}

void riftwild_chart_record(void) BANKED {
    u8 field = run_state.world_screen;
    u8 ne, sw, se, i;
    u16 off;
    if (field >= RIFTWILD_CHART_FIELDS) return;
    // The node covers the field's north-west, so the cell beside it speaks
    // for the whole north half; the two below are the southern quadrants.
    ne = area_feature(1, 1, 28);
    sw = area_feature(1, 16, 14);
    se = area_feature(16, 16, 14);
    // An empty quadrant still marks the field recorded: 0 means "unknown".
    if (!(ne | sw | se)) se = BGT_GRASS;
    chart_open();
    if (!chart_current()) {
        const u8 *seed = (const u8 *)&run_state.run_seed;
        SRAM_BASE[0] = 'Q'; SRAM_BASE[1] = 'T'; SRAM_BASE[2] = CHART_VERSION;
        for (i = 0; i < 4; ++i) SRAM_BASE[3 + i] = seed[i];
        SRAM_BASE[7] = chart_epoch();
        for (off = 0; off < CHART_BYTES; ++off)
            SRAM_BASE[CHART_DATA + off] = 0;
    }
    off = (u16)(CHART_DATA + field * RIFTWILD_CHART_CELLS);
    SRAM_BASE[off] = ne;
    SRAM_BASE[off + 1] = sw;
    SRAM_BASE[off + 2] = se;
    chart_close();
}

// BG tile data address for slots below 128 under either LCDC addressing.
static const u8 *bg_tile(u8 slot) {
    return (const u8 *)(((LCDC_REG & LCDCF_BG8000) ? 0x8000u : 0x9000u)
        + (u16)slot * 16u);
}

// The Compass atlas reuses the field's mountain and reed slots. Copy that
// art first (LCD off, VBK 0: VRAM reads directly), then park it in the
// dungeon-only Big Goal slots.
void riftwild_chart_load_tiles(void) BANKED {
    u8 buf[32];
    const u8 *src = bg_tile(BGT_WILD_MOUNTAIN);
    u8 k;
    for (k = 0; k < 32; ++k) buf[k] = src[k];
    tiles_load_area_labels();
    tiles_load_map_bg();
    set_bkg_data(RIFTWILD_CHART_ART_SLOT, 2, buf);
}

// A sinkhole's body is a flat block that reads as nothing at Compass scale,
// so it shows its own bank-1 north lip instead: a pit under a rim, in the
// field's crack palette (#291 slice 4). A mountain shows the field's own
// lone crag (bank 1) rather than the bank-0 mountain tile, which the field
// always covers with crag art (#291 slice 5). A tree likewise shows the
// field's own lone tree (#291 slice 6).
// Water quadrants show the field's own bank-1 shoreline (#291 slice 7),
// picked from the four neighbouring chart cells by the field's rules
// (riftwild_setpiece.c dress_cell). An edge needs known land beyond it:
// a node (a channel runs under it), the map edge, fog and an unrecorded
// field all count as water, so no shore is drawn into the unknown.
static u8 chart_water_at(u8 x, u8 y) {
    u8 dx, dy, cell;
    u16 off;
    if (x < 1 || x > 12 || y < 2 || y > 13) return 1;
    dx = (u8)((x - 1) & 1);
    dy = (u8)((y - 2) & 1);
    if (!(dx | dy)) return 1;
    cell = (u8)(((u8)(y - 2) >> 1) * 6 + ((u8)(x - 1) >> 1));
    if (!run_state_world_cell_seen(cell)) return 1;
    off = (u16)(CHART_DATA + cell * RIFTWILD_CHART_CELLS);
    if (!(SRAM_BASE[off] | SRAM_BASE[off + 1] | SRAM_BASE[off + 2]))
        return 1;
    return SRAM_BASE[off + ((dx & dy) ? 2 : dy)] == BGT_WILD_WATER;
}

static u8 chart_shore(u8 x, u8 y, u8 *attr) {
    u8 n = !chart_water_at(x, (u8)(y - 1));
    u8 s = !chart_water_at(x, (u8)(y + 1));
    u8 w = !chart_water_at((u8)(x - 1), y);
    u8 e = !chart_water_at((u8)(x + 1), y);
    u8 land = (u8)(n + s + w + e);
    u8 a = BGPAL_DOOR | 0x08;   // VRAM bank 1
    u8 t;
    if (!land) return BGT_WILD_WATER;   // open water: the bank-0 body
    if (land == 4) {
        t = RWA_SHORE_LONE;
    } else if (land == 3) {
        if (!s) t = RWA_SHORE_CAP_N;
        else if (!n) { t = RWA_SHORE_CAP_N; a |= 0x40; }
        else if (!e) t = RWA_SHORE_CAP_W;
        else { t = RWA_SHORE_CAP_W; a |= 0x20; }
    } else if (land == 2 && ((n && s) || (w && e))) {
        t = n ? RWA_SHORE_STRAIT_H : RWA_SHORE_STRAIT_V;
    } else {
        if (s && !n) a |= 0x40;
        if (e && !w) a |= 0x20;
        if ((n || s) && (w || e)) t = RWA_SHORE_NW;
        else if (n || s) t = RWA_SHORE_N;
        else t = RWA_SHORE_W;
    }
    *attr = a;
    return t;
}

static void chart_put(u8 x, u8 y, u8 tile) {
    u8 attr = (tile == BGT_WILD_WATER) ? BGPAL_DOOR : BGPAL_FLOOR;
    if (tile == BGT_GRASS) return;   // recorded, but open ground
    if (tile == BGT_WILD_HOLE) {
        tile = RWA_HOLE_N;
        attr = BGPAL_CRACK | 0x08;   // VRAM bank 1
    } else if (tile == BGT_WILD_MOUNTAIN || tile == BGT_TREE) {
        tile = (tile == BGT_TREE) ? RWA_TREE_LONE : RWA_CRAG_LONE;
        attr = BGPAL_FLOOR | 0x08;   // VRAM bank 1
    } else if (tile == BGT_WILD_WATER) {
        tile = chart_shore(x, y, &attr);
    } else if (tile == BGT_WILD_REEDS) {
        tile = (u8)(tile - BGT_WILD_MOUNTAIN + RIFTWILD_CHART_ART_SLOT);
    }
    VBK_REG = 0; set_bkg_tiles(x, y, 1, 1, &tile);
    VBK_REG = 1; set_bkg_tiles(x, y, 1, 1, &attr);
    VBK_REG = 0;
}

// A field's climate ground is fixed by its zone row (riftwild_terrain.c
// climate_floor): frost north, marsh and dunes in the two southern rows.
// The ground tiles themselves are flat colour 0, which every Compass palette
// shares with the background, so a ground cell shows the climate's own
// bank-1 detail mark instead (loaded with the field, and the Compass never
// writes VRAM bank 1): a drift in the cool landmark palette, a shell in the
// shop's gold, a puddle in the base green. Grass rows stay blank (#291
// slice 3).
#define BGPAL_SHOP 5
static void chart_ground(u8 x, u8 y, u8 row) {
    u8 tile, attr;
    if (row == 0) {
        tile = RWA_SNOW_DRIFT; attr = BGPAL_DOOR;
    } else if (row == 4) {
        tile = RWA_MUD_PUDDLE; attr = BGPAL_FLOOR;
    } else if (row == 5) {
        tile = RWA_SAND_SHELL; attr = BGPAL_SHOP;
    } else {
        return;
    }
    attr |= 0x08;   // VRAM bank 1
    VBK_REG = 0; set_bkg_tiles(x, y, 1, 1, &tile);
    VBK_REG = 1; set_bkg_tiles(x, y, 1, 1, &attr);
    VBK_REG = 0;
}

// Each node is the north-west corner of its field's 2x2 block: the cell
// east of it shows the field's north half, the two below its SW and SE
// quadrants. Drawn before the
// grid, so nodes and walked paths keep their exact tiles. Unseen fields
// stay fogged.
void riftwild_chart_draw(void) BANKED {
    u8 r, c, cell = 0;
    u16 off = CHART_DATA;
    chart_open();
    if (chart_current()) {
        for (r = 0; r < 6; ++r)
            for (c = 0; c < 6; ++c, ++cell, off += RIFTWILD_CHART_CELLS) {
                u8 x = (u8)(1 + 2 * c), y = (u8)(2 + 2 * r);
                u8 ne = SRAM_BASE[off], sw = SRAM_BASE[off + 1];
                u8 se = SRAM_BASE[off + 2];
                if (!run_state_world_cell_seen(cell)) continue;
                // Unrecorded (all zero): fog, as before.
                if (!(ne | sw | se)) continue;
                if (ne) chart_put((u8)(x + 1), y, ne);
                else chart_ground((u8)(x + 1), y, r);
                if (sw) chart_put(x, (u8)(y + 1), sw);
                else chart_ground(x, (u8)(y + 1), r);
                if (se && se != BGT_GRASS)
                    chart_put((u8)(x + 1), (u8)(y + 1), se);
                else chart_ground((u8)(x + 1), (u8)(y + 1), r);
            }
    }
    chart_close();
}

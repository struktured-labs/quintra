#pragma bank 48   /* pinned: banks 1-31 are full (CLAUDE.md) */
// Huge boss wrecks (#1443). Spec: the "After the kill" sections of
// docs/superpowers/specs/2026-12-15-huge-golem.md and -huge-hydra.md.
//
// A huge Golem's statue and a huge Hydra's coil are BG tiles stamped straight
// into VRAM (not room_tilemap). After the kill they stay as scenery the hero
// can cross; this draws that scenery as a wreck. The collapse: the live body
// sinks BOSS_WRECK_SLUMP rows into the floor, one every
// BOSS_WRECK_STEP_FRAMES, then the wreck replaces it. The slump uses only
// the live tiles; at the break the box is floored first, then the wreck's
// tiles go into the same VRAM ids, so no frame shows the live map drawn
// with wreck tile data. Writes go a box row at a time (a tile row, then an
// attr row), as room_draw_tilemap does.
#include <gb/gb.h>
#include <gb/cgb.h>

#include "core/types.h"
#include "game/boss_wreck.h"
#include "game/golem_huge.h"
#include "game/entity.h"
#include "game/procgen.h"
#include "game/run_state.h"
#include "game/spawn_reach.h"
#include "render/large_boss.h"
#include "game/room.h"
#include "generated/stages.h"
#include "render/boss_wreck_gen.h"
#include "render/palette.h"
#include "render/tiles.h"

#define BOSS_WRECK_SLUMP       3   // rows the live body sinks before it breaks
#define BOSS_WRECK_STEP_FRAMES 5

typedef struct {
    u8 w, h;
    const u8 *count, *tiles, *map, *attr, *live_map, *live_attr;
} wreck_art_t;

static const wreck_art_t wreck_art[2] = {
    { BW_GOLEM_W, BW_GOLEM_H, &bw_golem_count, bw_golem_tiles, bw_golem_map,
      bw_golem_attr, bw_golem_live_map, bw_golem_live_attr },
    { BW_HYDRA_W, BW_HYDRA_H, &bw_hydra_count, bw_hydra_tiles, bw_hydra_map,
      bw_hydra_attr, bw_hydra_live_map, bw_hydra_live_attr },
};

static const wreck_art_t *art(void) {
    return &wreck_art[gh_statue_skin == HYDRA_SKIN ? 1 : 0];
}

// One box row (the widest box is 12), in the BFS queue's head: written
// and read only inside one stamp or slump call, which never floods
// (spawn_reach.h), and WRAM is full.
#define row_t (SCRATCH_WRECK_ROWS)
#define row_a (SCRATCH_WRECK_ROWS + 12)

// The box row `y` (box-relative) from row_t / row_a.
static void put_row(u8 y, u8 w) {
    u8 by = (u8)(gh_box_y + y);
    VBK_REG = 0;
    set_bkg_tiles(gh_box_x, by, w, 1, row_t);
    VBK_REG = 1;
    set_bkg_tiles(gh_box_x, by, w, 1, row_a);
    VBK_REG = 0;
}

// The arena floor under box cell x of box row y: the body is not in
// room_tilemap, so the tile there is the floor a room draw lays
// (render_attr gives floor tiles BGPAL_FLOOR).
static void floor_cell(u8 x, u8 y) {
    // room_floor_cell, not room_tilemap: a walked Sun Golem (#1583) can end
    // past ROOM_W, where the row read would wrap into the next one.
    room_floor_cell((u8)(gh_box_x + x), (u8)(gh_box_y + y), &row_t[x], &row_a[x]);
}

// The live body sunk `rows` into the floor: each box row shows the live row
// `rows` above it; the top `rows` rows are floor.
static void slump(u8 rows) {
    const wreck_art_t *a = art();
    u8 x, y, i;
    for (y = 0; y < a->h; ++y) {
        for (x = 0; x < a->w; ++x) {
            if (y < rows) { floor_cell(x, y); continue; }
            i = (u8)((u8)(y - rows) * a->w + x);
            if (a->live_map[i]) { row_t[x] = a->live_map[i]; row_a[x] = a->live_attr[i]; }
            else floor_cell(x, y);
        }
        put_row(y, a->w);
    }
}

// The wreck's palette is BG 2 (BGPAL_CRYSTAL), not the live body's 5: the
// HUD's Will meter and notices own 5 and reload it after the kill, which
// left the dead body purple on black. While the wreck is up nothing else in
// its arena draws in 2: the kill floors the Colossus projection
// (room_unseal_doors) and the objective door takes the amber slot instead
// (room_render.c, room_doors.c). The loaders that put the stage's 2 back
// (room.c) call boss_wreck_reload_palette after, and a room draw stamps the
// wreck again (golem_huge_stamp).
static void load_palette(u8 dim) {
    u16 body[4];
    const u16 *pal = boss_stage_pal[gh_statue_skin];
    u8 i;
    // Open pixels read as floor: the live one, which room.c dims first.
    body[0] = palette_bg_shadow[BGPAL_FLOOR][2];
    for (i = 1; i < 4; ++i) body[i] = pal[i];
    if (dim)   // the pause dim's halving (room.c palette_bg_load_dimmed)
        for (i = 1; i < 4; ++i) body[i] = (u16)((body[i] >> 1) & 0x3DEF);
    palette_bg_load(BGPAL_CRYSTAL, body);
}

u8 boss_wreck_up(void) BANKED {
    return gh_statue == GH_STATUE_UP && procgen_current_room_is_boss
        && gh_statue_room == run_state.room_counter
        && (gh_statue_skin == GOLEM_SKIN || gh_statue_skin == HYDRA_SKIN)
        && !GOLEM_STATUE_STANDS();
}

void boss_wreck_reload_palette(u8 dim) BANKED {
    if (boss_wreck_up()) load_palette(dim);
}

// A room draw paints the objective door in BGPAL_CRYSTAL (render_attr),
// which the wreck owns: repaint those door cells amber, as note rooms do
// (room_doors.c, which does the same at the unseal). The door is on the
// room's edge rows and columns; only cells whose attr is palette 2 change.
static void amber_objective_door(void) {
    u8 x, y, at;
    for (y = 0; y < ROOM_H; ++y)
        for (x = 0; x < ROOM_W; ++x) {
            if (y && y != ROOM_H - 1 && x && x != ROOM_W - 1) {
                x = ROOM_W - 2;   // the interior: jump to the east column
                continue;
            }
            if (room_tilemap[y][x] != BGT_DOOR) continue;
            VBK_REG = 1;
            at = get_vram_byte(get_bkg_xy_addr(x, y));
            if ((at & 7) == BGPAL_CRYSTAL)
                set_vram_byte(get_bkg_xy_addr(x, y), (u8)((at & 0xF8) | BGPAL_CRACK));
            VBK_REG = 0;
        }
}

void boss_wreck_stamp(u8 clear_empty) BANKED {
    const wreck_art_t *a = art();
    const u8 *src = a->tiles;
    u8 x, y, i, t = *a->count;
    boss_wreck_step = 0;
    if (clear_empty) {
        // Mid-play: the slumped live body still shows these ids, so floor
        // the box before its tiles are overwritten.
        for (y = 0; y < a->h; ++y) {
            for (x = 0; x < a->w; ++x) floor_cell(x, y);
            put_row(y, a->w);
        }
    }
    // The live body's ids, in its order: 40..54, 9..20, 55..63.
    VBK_REG = 1;
    set_bkg_data(40, t < 15 ? t : 15, src);
    if (t > 15) {
        src += 15 * 16;
        t -= 15;
        set_bkg_data(9, t < 12 ? t : 12, src);
        if (t > 12) set_bkg_data(55, (u8)(t - 12), src + 12 * 16);
    }
    VBK_REG = 0;
    load_palette(0);
    for (y = 0; y < a->h; ++y) {
        for (x = 0; x < a->w; ++x) {
            i = (u8)(y * a->w + x);
            if (a->map[i]) { row_t[x] = a->map[i]; row_a[x] = a->attr[i]; }
            else floor_cell(x, y);
        }
        // Without clear_empty a room draw has just laid the floor, which
        // floor_cell reproduces cell for cell, so the whole row is written.
        put_row(y, a->w);
    }
    if (!clear_empty) amber_objective_door();
}

void boss_wreck_tick(void) BANKED {
    // Only in the dead boss's own arena. Elsewhere the step and wait bytes
    // are other rooms' trap state: leave them alone (the arena's next room
    // draw clears the step).
    if (gh_statue != GH_STATUE_UP || !procgen_current_room_is_boss
        || gh_statue_room != run_state.room_counter
        || (gh_statue_skin != GOLEM_SKIN && gh_statue_skin != HYDRA_SKIN))
        return;
    if (boss_wreck_wait) {
        boss_wreck_wait--;
        return;
    }
    if (boss_wreck_step <= BOSS_WRECK_SLUMP) {
        slump(boss_wreck_step);
        boss_wreck_step++;
        boss_wreck_wait = BOSS_WRECK_STEP_FRAMES;
        return;
    }
    boss_wreck_stamp(1);
}

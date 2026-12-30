#pragma bank 8

#include <gb/gb.h>
#include <gb/cgb.h>
#include <gbdk/console.h>

#include "audio/sfx.h"
#include "core/types.h"
#include "game/cache_court.h"
#include "game/dungeon_law.h"
#include "game/law_lock.h"
#include "game/player.h"
#include "game/entity.h"
#include "game/procgen.h"
#include "game/procgen_spawn.h"
#include "game/puzzle.h"
#include "game/room.h"
#include "game/run_state.h"
#include "game/sram.h"
#include "render/text.h"
#include "render/tiles.h"

#define LAW_SWITCH_X 3
#define LAW_SWITCH_Y 8

extern u8 entity_anim_counter;

// Feedback/persistence is completed by the resident room loop after this
// banked call returns. That avoids stacking an SRAM far call underneath the
// live multi-VBlank architecture rewrite.
u8 dungeon_law_toggle_pending;

// #1092: the current room's law switch or altar tile, 0xFF when it has none.
// Room generation clears it and dungeon_law_apply_room sets it, so the room
// loop can pulse the tile without recomputing the room's law every frame.
u8 law_switch_x = 0xFF;
u8 law_switch_y;

static const char *const law_names[3] = {
    "PRISM", "THORN", "STONE",
};

static u8 law_room_active(void) {
    return (!run_state.world_mode
        && !RUN_ROOM_IS_TOWN(run_state.room_counter)
        && procgen_current_room_is_large
        // The generated Trial, Waystone, and phase circuit are authored
        // after terrain. Ambient Law architecture must never overwrite a
        // cairn, rune, remote switch, or gate and leave a mandatory chamber
        // visibly locked but mechanically unsolvable.
        && room_puzzle_kind == PUZZLE_NONE) ? 1 : 0;
}

static u8 law_room_has_switch(void) {
    // Every Compass row begins with an altar. The state therefore remains
    // revisable throughout a 20..30-cell expedition without scattering an
    // interactive plate into every combat formation. A Law Lock dungeon
    // replaces these with its validated per-region altars (law_lock.c).
    // #1166: the room tests come first; they decide alone whenever they
    // fail. law_lock_active() solves the stage's maze when its cache is
    // stale, and a Colossus kill makes it stale: the first A press in the
    // arena afterwards (this runs on every press) solved the NEXT
    // dungeon's maze in one pass, a ~25-frame freeze, with roles the
    // Riftwild gate then rebuilds anyway (riftwild_gate_prepare_law_lock).
    if (!law_room_active() || (run_state_dungeon_local() % 6) != 0) return 0;
    return law_lock_active() ? 0 : 1;
}

static void law_set_raw(u8 x, u8 y, u8 tile) {
    if (y < ROOM_H) {
        if (x < ROOM_W) room_tilemap[y][x] = tile;
        else room_world_extension[y][x - ROOM_W] = tile;
    } else room_world_bottom[y - ROOM_H][x] = tile;
}

#define FACE_ART_SWITCH { 0x3F, 0x00, 0x7F, 0x3F, 0xC0, 0x7F, 0xDF, 0x7F, 0xDF, 0x7C, 0xDE, 0x7B, 0xDD, 0x77, 0xDB, 0x77 }
#define FACE_ART_WAX { 0x3F, 0x00, 0x7F, 0x3F, 0xC0, 0x7F, 0xDF, 0x7F, 0xDF, 0x7E, 0xDE, 0x7D, 0xDC, 0x7B, 0xD8, 0x77 }
#define FACE_ART_WANE { 0x3F, 0x00, 0x7F, 0x3F, 0xC0, 0x7F, 0xDF, 0x7F, 0xDF, 0x7E, 0xDF, 0x7D, 0xDF, 0x7A, 0xDE, 0x74 }
#define FACE_GLINT_BITS 0x18
// #2007: the top-left quarter of each face, 2bpp; the other three are its
// mirror images. A raised plate with a dark rim; the switch carries a latch, a
// WAX altar a full gem, a WANE altar an empty ring.
static const u8 face_art[3][16] = {
    FACE_ART_SWITCH,
    FACE_ART_WAX,
    FACE_ART_WANE,
};
// What is in VRAM: 1 + art, + 4 when shining; 0 unknown. (No initialiser: those
// live in bank 0.)
static u8 face_glint;

static void face_upload(u8 glint) {
    u8 buf[16], k, art;
    art = !law_lock_has_altar ? 0
        : (run_state.dungeon_law & DUNGEON_LAW_STATE_BIT) ? 2 : 1;
    if ((u8)(1 + art + (glint ? 4 : 0)) == face_glint) return;
    face_glint = (u8)(1 + art + (glint ? 4 : 0));
    for (k = 0; k < 16; ++k) buf[k] = face_art[art][k];
    // The shine: two bright pixels along the plate's top bevel, both planes.
    if (glint) { buf[4] |= FACE_GLINT_BITS; buf[5] |= FACE_GLINT_BITS; }
    CRITICAL {
        VBK_REG = 1;
        set_bkg_data(LAW_FACE_TILE, 1, buf);
        VBK_REG = 0;
    }
}

void dungeon_law_face_load(void) BANKED {
    face_glint = 0;
    face_upload(0);
}

static u8 law_attr(u8 tile) {
    if (tile == BGT_CRYSTAL) return BGPAL_CRYSTAL;
    if (tile == BGT_SPIKES) return BGPAL_CRACK;
    if (tile == BGT_SWITCH_PRESSED) return BGPAL_DOOR;
    if (tile == BGT_PILLAR) return BGPAL_WALL;
    return BGPAL_FLOOR;
}

static void law_set(u8 x, u8 y, u8 tile, u8 live) {
    u8 attr;
    law_set_raw(x, y, tile);
    if (!live) return;
    attr = tile == BGT_SWITCH ? LAW_FACE_ATTR(x, y, BGPAL_DOOR) : law_attr(tile);
    wait_vbl_done();
    VBK_REG = 0;
    set_bkg_tiles(ROOM_BG_MAP_X(x), ROOM_BG_MAP_Y(y), 1, 1, &tile);
    VBK_REG = 1;
    set_bkg_tiles(ROOM_BG_MAP_X(x), ROOM_BG_MAP_Y(y), 1, 1, &attr);
    VBK_REG = 0;
}

static void law_apply_room(u8 live) {
    u8 x, y;
    u8 state;
    u8 kind;
    u8 material;
    u8 h_gap, v_gap;
    if (!law_room_active()) return;
    run_state_ensure_dungeon_law();
    state = (run_state.dungeon_law & DUNGEON_LAW_STATE_BIT) ? 1 : 0;
    kind = run_state.dungeon_law & DUNGEON_LAW_KIND_MASK;
    material = (kind == 0) ? BGT_CRYSTAL
        : (kind == 1) ? BGT_SPIKES : BGT_PILLAR;

    // Two persistent architecture phrases make the state legible from
    // opposite camera sectors. WAX and WANE move a body-wide opening rather
    // than merely recoloring scenery; Prism can be shattered, Thorn can be
    // crossed at a health cost, and Stone demands navigation.
    // Stage silhouettes own the western 20x17 identity screen. Put the
    // mutable Law in the guaranteed far-east and southern court aprons so
    // the two systems compose instead of sandwiching decorative 8px slits.
    // The western altar remains an immediate, readable control point.
    // A Farfold Cache has walls of its own, turned by the seed (#1820): these
    // two would cross them.
    h_gap = state ? 25 : 22;
    if (cache_court_corner == CACHE_COURT_NONE) for (x = 21; x <= 27; ++x)
        law_set(x, 5, (x == h_gap || x == (u8)(h_gap + 1))
            ? BGT_FLOOR2 : material, live);
    v_gap = state ? 27 : 24;
    if (cache_court_corner == CACHE_COURT_NONE)
      for (y = 24; y <= 29; ++y)
        law_set(26, y, (y == v_gap || y == (u8)(v_gap + 1))
            ? BGT_FLOOR2 : material, live);

    if (law_room_has_switch()) {
        // #2007: the face covers (3..4, 8..9), three tiles inside the west
        // doorway, as the pad's middle did.
        law_switch_x = LAW_SWITCH_X;
        law_switch_y = LAW_SWITCH_Y;
        for (y = LAW_SWITCH_Y; y <= LAW_SWITCH_Y + 1; ++y)
            for (x = LAW_SWITCH_X; x <= LAW_SWITCH_X + 1; ++x)
                law_set(x, y, BGT_SWITCH, live);
    }
}

void dungeon_law_apply_room(u8 live) BANKED {
    law_apply_room(live);
    law_lock_apply_room(live);
    law_switch_x = 0xFF;
    if (law_lock_has_altar) {
        law_switch_x = law_lock_altar_x;
        law_switch_y = law_lock_altar_y;
    } else if (law_room_has_switch()) {
        law_switch_x = LAW_SWITCH_X;
        law_switch_y = LAW_SWITCH_Y;
    }
    if (law_switch_x != 0xFF) dungeon_law_face_load();
}

// Any of the face's four tiles.
static u8 law_switch_at(u8 tx, u8 ty) {
    if (law_lock_has_altar)
        return (u8)(tx - law_lock_altar_x) < 2u && (u8)(ty - law_lock_altar_y) < 2u;
    return law_room_has_switch() && (u8)(tx - LAW_SWITCH_X) < 2u
        && (u8)(ty - LAW_SWITCH_Y) < 2u;
}

// #1147: the live toggle moves the wall's opening, and the new wall can close
// over a body standing in the old one (a sleeping Shade in stage-8 room 174
// stood inside a pillar until it woke). A body that fitted before the rewrite
// and does not after moves to the nearest cell its spawn rule accepts, the
// same search a mid-room spawn uses (procgen_settle_spawn, #1098).
static u32 law_bodies_clear(void) {
    u8 i;
    u32 mask = 0;
    for (i = 0; i < MAX_ENTITIES; ++i)
        if ((entities[i].flags & EF_ACTIVE) && entities[i].type == ENT_ENEMY
            && procgen_spawn_clear(i))
            mask |= (u32)1 << i;
    return mask;
}

// The first pixel row below the row-5 wall (dungeon_law.c, law_apply_room).
#define LAW_ROW_WALL_BELOW_PX 48

static u8 law_try_toggle_at(u8 tx, u8 ty) {
    u32 before;
    u8 i;
    if (!law_switch_at(tx, ty)) return 0;
    before = law_bodies_clear();
    run_state.dungeon_law ^= DUNGEON_LAW_STATE_BIT;
    if (law_lock_has_altar) dungeon_law_apply_room(1);
    else law_apply_room(1);
    for (i = 0; i < MAX_ENTITIES; ++i)
        if ((before & ((u32)1 << i)) && !procgen_spawn_clear(i)) {
            // #2045: a body the row-5 wall closed over (its top is on row 5
            // or above; the column wall starts at row 24) settles downward,
            // into the court, never up into the side hall's alcove.
            if (FIX8_TO_INT(entities[i].y) < LAW_ROW_WALL_BELOW_PX)
                procgen_settle_spawn_down(i);
            else procgen_settle_spawn(i);
        }
    dungeon_law_toggle_pending = 1;
    return 1;
}

// #2007: the hero's feet point (x + 8, y + 12) counts anywhere on the 16x16
// face, exactly what is drawn (#1092 asked for that; #1717 had grown it to a
// 24x24 pad around one tile). A shot counts on any of its four tiles.
static u8 law_player_on_switch(void) {
    i16 dx, dy;
    if (law_lock_has_altar) {
        law_switch_x = law_lock_altar_x;
        law_switch_y = law_lock_altar_y;
    } else if (law_room_has_switch()) {
        law_switch_x = LAW_SWITCH_X;
        law_switch_y = LAW_SWITCH_Y;
    } else return 0;
    dx = (i16)(player.x + 8) - (i16)((i16)law_switch_x * 8);
    dy = (i16)(player.y + 12) - (i16)((i16)law_switch_y * 8);
    return dx >= 0 && dx < 16 && dy >= 0 && dy < 16;
}

// #226: is the hero standing on the room's law altar or switch?
u8 dungeon_law_player_at_switch(void) BANKED {
    return law_player_on_switch();
}

u8 dungeon_law_try_toggle_at(u8 tx, u8 ty) BANKED {
    return law_try_toggle_at(tx, ty);
}

u8 dungeon_law_try_player_toggle(void) BANKED {
    if (!law_player_on_switch()) return 0;
    return law_try_toggle_at(law_switch_x, law_switch_y);
}

// #2007: no flashing. The face reads by its shape and colour; for 16 frames
// in every 128 a shine crosses its top bevel (the art, not the palette).
void dungeon_law_switch_pulse(void) BANKED {
    if (run_state.world_mode || RUN_ROOM_IS_TOWN(run_state.room_counter))
        return;
    face_upload((entity_anim_counter & 0x70) == 0x70);
}

void dungeon_law_draw_pack(void) BANKED {
    // RIFTWILD or VILLAGE has the whole row: there is no law outdoors.
    if (run_state.world_mode || RUN_ROOM_IS_TOWN(run_state.room_counter)) return;
    gotoxy(8, 2);   // clear of "S10", the descent after a win
    run_state_ensure_dungeon_law();
    text_write(law_names[run_state.dungeon_law & DUNGEON_LAW_KIND_MASK]);
    text_write("/");
    text_write((run_state.dungeon_law & DUNGEON_LAW_STATE_BIT)
        ? "WANE" : "WAX");
}

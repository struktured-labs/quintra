#pragma bank 72   /* the 2 MiB cartridge's upper half; bank 45 is full */
// Falling into a pit (trap_hazards.h): the teeter at the lip (#1929), the
// fall, the climb back out, and how a pit looks.
#include <gb/gb.h>
#include "audio/sfx.h"
#include "core/types.h"
#include "game/entity.h"
#include "game/pickup.h"
#include "game/player.h"
#include "game/room.h"
#include "game/procgen.h"
#include "game/run_state.h"
#include "game/stage_event.h"
#include "game/trap_hazards.h"
#include "game/trap_holes.h"
#include "game/waygear.h"
#include "input/input.h"
#include "render/hud.h"
#include "render/tiles.h"

// ------------------------------------------------------------ the look

// Colour 0 black, 1 steel, 3 red. Right-hand tiles are these, X-flipped.
static const u8 edge[PIT_ART_TILES][16] = {
    // top edge
    { 0xFF, 0xDE, 0xFF, 0xB3, 0xFF, 0x00, 0xDD, 0x00,
      0x95, 0x00, 0x91, 0x00, 0x10, 0x00, 0x00, 0x00 },
    // top-left corner
    { 0x7F, 0x77, 0xFF, 0xD9, 0xFF, 0xA0, 0xF7, 0xC0,
      0xE5, 0x80, 0xE1, 0xC0, 0xC0, 0x80, 0xC0, 0xC0 },
    // left side
    { 0xC0, 0xC0, 0xC0, 0x80, 0xE0, 0xC0, 0xC0, 0x80,
      0xC0, 0x40, 0xC0, 0xC0, 0xE0, 0x80, 0xC0, 0xC0 },
    // bottom-left corner
    { 0xC0, 0xC0, 0xC0, 0x80, 0xC0, 0xC0, 0xE0, 0xC0,
      0xC0, 0x80, 0xE0, 0xC0, 0xFB, 0xE0, 0x7F, 0x7B },
    // bottom edge
    { 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
      0x00, 0x00, 0x20, 0x00, 0xDD, 0x00, 0xFF, 0xEF },
    // a collapsed plate, one tile
    { 0x7E, 0x5A, 0xFF, 0x81, 0xDB, 0x81, 0x91, 0x81,
      0x81, 0x81, 0xC3, 0x81, 0xE7, 0xC3, 0x7E, 0x7E },
    // a plate about to go
    { 0x5B, 0x5B, 0x80, 0x80, 0x22, 0x22, 0x94, 0x94,
      0x88, 0x88, 0x14, 0x14, 0xA1, 0xA1, 0xDA, 0xDA },
};
#define E_TOP  0
#define E_TL   1
#define E_LEFT 2
#define E_BL   3
#define E_BOT  4

void trap_pit_art(void) BANKED {
    static const u8 dark[16] = { 0 };
    VBK_REG = 1;
    set_bkg_data(BGT_PIT, 1, dark);
    set_bkg_data(PIT_ART, PIT_ART_TILES, edge[0]);
    VBK_REG = 0;
}

static u8 pit_at(u8 x, u8 y) {
    return room_tile_at_px((i16)x << 3, (i16)y << 3) == BGT_PIT;
}

u8 trap_pit_look(u8 x, u8 y, u8 *attr) BANKED {
    // The neighbour outside the 2x2 cell on each axis; inside it is all pit.
    u8 side = !pit_at((x & 1) ? (u8)(x + 1) : (u8)(x - 1), y);
    u8 end = !pit_at(x, (y & 1) ? (u8)(y + 1) : (u8)(y - 1));
    *attr = (u8)(BGA_PIT | ((x & 1) ? 0x20u : 0u));
    if (end) {
        if (y & 1) return (u8)(PIT_ART + (side ? E_BL : E_BOT));
        return (u8)(PIT_ART + (side ? E_TL : E_TOP));
    }
    return side ? (u8)(PIT_ART + E_LEFT) : BGT_PIT;
}

void trap_pit_ring(u8 x, u8 y) BANKED {
    u8 i, j, tx, ty, show, attr;
    for (j = 0; j < 4; ++j)
        for (i = 0; i < 4; ++i) {
            if ((u8)(i - 1) < 2 && (u8)(j - 1) < 2) continue;
            tx = (u8)(x + i - 1);
            ty = (u8)(y + j - 1);
            if (!pit_at(tx, ty)) continue;
            show = trap_pit_look(tx, ty, &attr);
            VBK_REG = 0;
            set_bkg_tiles(ROOM_BG_MAP_X(tx), ROOM_BG_MAP_Y(ty), 1, 1, &show);
            VBK_REG = 1;
            set_bkg_tiles(ROOM_BG_MAP_X(tx), ROOM_BG_MAP_Y(ty), 1, 1, &attr);
        }
    VBK_REG = 0;
}

u8 trap_pit_told;
static u8 speck;                 // the row the specks are on

// A steel speck falls through the inside and the bottom corners: one row
// every eighth pass, two tiles' art.
void trap_pit_live(void) BANKED {
    u8 buf[16], i, row;
    row = (u8)(entity_anim_counter >> 3) & 7;
    if (row != speck) {                      // the counter can skip a value
        speck = row;
        for (i = 0; i < 16; ++i) buf[i] = 0;
        buf[(u8)(row << 1)] = 0x04;
        VBK_REG = 1;
        set_bkg_data(BGT_PIT, 1, buf);
        for (i = 0; i < 16; ++i) buf[i] = edge[E_BL][i];
        if (row < 6) buf[(u8)(row << 1)] |= 0x02;
        set_bkg_data(PIT_ART + E_BL, 1, buf);
        VBK_REG = 0;
    }
    row = (u8)run_state.run_seed | 1u;
    if (trap_pit_told == row || RUN_IS_EASY() || TRAP_HERO_CROSSES_PITS()) return;
    for (i = 0; i < 4; ++i) {
        static const i8 dx[4] = { 32, -16, 8, 8 };
        static const i8 dy[4] = { 12, 12, 36, -12 };
        if (room_tile_at_px((i16)player.x + dx[i], (i16)player.y + dy[i])
            != BGT_PIT) continue;
        trap_pit_told = row;
        hud_show_word(NW_LETHAL);
        return;
    }
}

// ------------------------------------------------------------ the fall

static u8 pit_under(ppos_t x, ppos_t y) {
    u8 t = room_tile_at_px(x + 8, y + 12);
    return t == BGT_PIT || (t == BGT_VOID
        && room_stage_event_kind == STAGE_EVENT_FADING_FLOOR);
}

// No step is clear while any of the hero's feet are on the hole a plate left.
// The lane between the two rows of plates (rows 8 and 9) always is: put them
// at its near side, clear of the plate.
static void off_plate(void) {
    player.y = (u8)((player.y + 12) >> 3) < 9 ? 56 : 64;
}

static void climb_out(u8 grace) {
    if (!pit_under(trap_safe_x, trap_safe_y)
        && room_player_position_clear(trap_safe_x, trap_safe_y)) {
        player.x = trap_safe_x;
        player.y = trap_safe_y;
    } else {
        if (room_stage_event_kind == STAGE_EVENT_FADING_FLOOR) off_plate();
        else trap_holes_stumble_off();
        trap_safe_x = player.x;
        trap_safe_y = player.y;
    }
    if (player.iframes < grace) player.iframes = grace;
    // A held direction would walk straight back in; for a moment the lip
    // just pushes the hero back to solid ground.
    TRAP_S->fall_grace = 60;
}

static u8 trap_pit_fall(void) {
    u8 cost = room_stage_event_kind == STAGE_EVENT_FADING_FLOOR ? 1 : 2;
    room_shake(2, 14);
    sfx_play(SFX_HURT);
    // Easy keeps falls recoverable while a heart remains, like its collapsing
    // plates (half a heart there): back to the last solid footing.
    if (RUN_IS_EASY() && player.hp > cost) {
        player.hp = (u8)(player.hp - cost);
        hud_redraw_hp();
        climb_out(60);
        return 0;
    }
    player.hp = 0;
    if (pickup_try_phoenix_revive()) {
        // The revive restores half the hearts and 120 i-frames; the hero
        // wakes on the last solid ground instead of at the bottom.
        climb_out(120);
        return 0;
    }
    return 1;
}

// The middle of the 2x2 hole (or of the one-tile plate) under the feet.
static void over_hole(void) {
    u8 tx = (u8)((player.x + 8) >> 3), ty = (u8)((player.y + 12) >> 3);
    if (room_stage_event_kind == STAGE_EVENT_FADING_FLOOR) {
        player.x = (ppos_t)(((u16)tx << 3) - 4u);
        player.y = (ppos_t)(((u16)ty << 3) - 8u);
    } else {
        player.x = (ppos_t)((u16)(tx & 0xFE) << 3);
        player.y = (ppos_t)(((u16)(ty & 0xFE) << 3) - 4u);
    }
    if (player.iframes < 3) player.iframes = 3;
}

// A long falling note: the sweep unit does the work.
static void whistle(void) {
    if (sfx_melody_locked()) return;
    sfx_claim_channels(30, 0);
    NR10_REG = 0x3D;
    NR11_REG = 0x80;
    NR12_REG = 0xF4;
    NR13_REG = 0x90;
    NR14_REG = 0x87;
}

// After the hero is drawn. The teeter rocks them a pixel; in the fall their
// four quarters close on the middle, and they are gone.
void trap_fall_draw(void) BANKED {
    u8 g = TRAP_S->fall_grace, d;
    if (!shadow_OAM[0].y) return;            // blinked away this frame
    if (g < TRAP_FALL) {
        if (entity_anim_counter & 4)
            for (d = 0; d < 4; ++d) shadow_OAM[d].x++;
        return;
    }
    d = (u8)(g - TRAP_FALL) >> 2;            // 0..7
    if (d > 6) {
        for (d = 0; d < 4; ++d) shadow_OAM[d].y = 0;
        return;
    }
    shadow_OAM[0].x += d; shadow_OAM[0].y += d;
    shadow_OAM[1].x -= d; shadow_OAM[1].y += d;
    shadow_OAM[2].x += d; shadow_OAM[2].y -= d;
    shadow_OAM[3].x -= d; shadow_OAM[3].y -= d;
}

// The hero's feet are over a pit this tick. 1: they fell to their death.
u8 trap_pit_step(void) BANKED {
    u8 g = TRAP_S->fall_grace;
    if (TRAP_HERO_CROSSES_PITS()) {
        // Solmar may have swapped to one in the middle of it.
        if (g >= TRAP_TEETER) TRAP_S->fall_grace = 0;
        // They hang over a pit, but no hero can step on a plate's hole.
        if (room_stage_event_kind == STAGE_EVENT_FADING_FLOOR) off_plate();
        return 0;
    }
    if (g >= TRAP_FALL) {
        // Falling: held over the hole, out of everything's reach.
        // The mark stays through a death, so the hero is not drawn again.
        if (g >= (u8)(TRAP_FALL + TRAP_FALL_TICKS)) return trap_pit_fall();
        TRAP_S->fall_grace = (u8)(g + 2u);
        over_hole();
        return 0;
    }
    if (!g) g = TRAP_TEETER;
    if (g & TRAP_TEETER) {
        // #1929: the lip holds a moment before the fall, so brushing a
        // pit is not death. It fills three times as fast as it drains
        // (trap_room_tick): a slow hero is not over the edge on every tick.
        if (g >= (u8)(TRAP_TEETER + 3u * TRAP_TEETER_TICKS)) {
            TRAP_S->fall_grace = TRAP_FALL + 2u;
            over_hole();
            whistle();
            return 0;
        }
        if ((g & 15) < 3) sfx_play(SFX_TICK);     // every fifth tick or so
        // One more than that drain takes.
        TRAP_S->fall_grace = (u8)(g + 4u);
    }
    // Only from right beside the lip: ground that opened underfoot (a crumble
    // cell, a plate) leaves the hero where they stand, to walk off.
    if (!pit_under(trap_safe_x, trap_safe_y)
        && (u8)((u8)(player.x - trap_safe_x) + 8u) <= 16u
        && (u8)((u8)(player.y - trap_safe_y) + 8u) <= 16u) {
        player.x = trap_safe_x;
        player.y = trap_safe_y;
    } else if (room_stage_event_kind == STAGE_EVENT_FADING_FLOOR) {
        // Toward the lane they hop clear.
        if (input_keys & ((u8)((player.y + 12) >> 3) < 9 ? J_DOWN : J_UP)) off_plate();
    }
    return 0;
}

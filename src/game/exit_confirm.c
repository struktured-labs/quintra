#pragma bank 33
// Destination prompt for village exits and Riftwild arches (#282).
// Kept out of room.c: bank 1 has almost no room.

#include <gb/gb.h>

#include "audio/sfx.h"
#include "core/types.h"
#include "game/exit_confirm.h"
#include "game/player.h"
#include "game/riftwild_den.h"
#include "game/secret_merchant.h"
#include "game/run_state.h"
#include "input/input.h"
#include "render/tiles.h"
#include "content.h"

// The prompt raises the window by three rows: the HUD stays whole on row 0
// above three text rows.
#define WY_PROMPT 112

// The destination reads like the area signage; the hint uses the HUD's
// MP blue, turning HUD red once armed.
#define PAL_TEXT  BGPAL_DOOR
#define PAL_HINT  6
#define PAL_ARMED 7

extern u8 shop_buy_a_latch;   // pickup.c; room_tick masks A while it is set

u8 exit_confirm;

// Room-safe HUD glyphs only (area signage plus the status letters), so no
// font load happens in the room. J, Q, Y and Z have no glyph and draw blank;
// no destination name a prompt can show uses them.
static const u8 letters[26] = {
    BGT_AREA_A, HUD_STATUS_B, HUD_STATUS_C, BGT_AREA_D, BGT_AREA_E,
    BGT_AREA_F, BGT_AREA_G, BGT_AREA_H, BGT_AREA_I, HUD_BLANK,
    BGT_AREA_K, BGT_AREA_L, BGT_AREA_M, BGT_AREA_N, BGT_AREA_O,
    BGT_AREA_P, HUD_BLANK, BGT_AREA_R, HUD_STATUS_S, BGT_AREA_T,
    HUD_STATUS_U, BGT_AREA_V, BGT_AREA_W, HUD_STATUS_X, HUD_BLANK,
    HUD_BLANK,
};

// One centred window row from two concatenated strings.
static void put_line(u8 row, const char *a, const char *b, u8 pal) {
    u8 cells[20];
    u8 len = 0, i, start;
    const char *s;
    for (s = a; *s; ++s) ++len;
    for (s = b; *s; ++s) ++len;
    if (len > 20) len = 20;
    // Bit 7: BG-over-OBJ priority. The room's residents stand where the
    // window rises, so the letters draw over them; only blank cells show
    // a sprite behind.
    for (i = 0; i < 20; ++i) cells[i] = (u8)(pal | 0x80);
    VBK_REG = 1; set_win_tiles(0, row, 20, 1, cells);
    for (i = 0; i < 20; ++i) cells[i] = HUD_BLANK;
    start = (u8)((20 - len) >> 1);
    s = a;
    for (i = 0; i < len; ++i) {
        char c;
        if (!*s) s = b;
        c = *s++;
        if (c >= 'A' && c <= 'Z')
            cells[start + i] = letters[(u8)(c - 'A')];
    }
    VBK_REG = 0; set_win_tiles(0, row, 20, 1, cells);
}

static const char *destination(void) {
    if ((exit_confirm & EC_PORTAL)
        && run_state_room_is_town((u8)(run_state.room_counter + 1)))
        return "VILLAGE";
    return run_state.bosses_beaten < N_STAGES
        ? stage_names[run_state.bosses_beaten] : "THE RIFT";
}

static void draw(u8 armed) {
    // Raised to WY 112, the HUD row now crosses the square's lower
    // residents. Give its cells BG priority too so they stay on top; the
    // next hud_init (room entry) rewrites the row's attributes.
    u8 hud[20], i;
    VBK_REG = 1;
    for (i = 0; i < 20; ++i) {
        while (STAT_REG & STATF_BUSY) {}
        hud[i] = (u8)(((volatile u8 *)0x9C00)[i] | 0x80);
    }
    set_win_tiles(0, 0, 20, 1, hud);
    VBK_REG = 0;
    put_line(1, "LEAVE ", !(exit_confirm & EC_PORTAL) ? "VILLAGE"
        : RUN_RIFTWILD_IS_HOLLOW() ? "HOLLOW" : "RIFTWILD", PAL_TEXT);
    put_line(2, "ENTER ", destination(), PAL_TEXT);
    put_line(3, armed ? "PRESS A AGAIN" : "PRESS A TWICE", "",
        armed ? PAL_ARMED : PAL_HINT);
    WY_REG = WY_PROMPT;
}

// Called every tick the hero stands on the exit. The gate reads this tick's
// presses from the input globals; the room's A latch keeps the prompt's A
// presses from also attacking, talking or spending Will.
static u8 gate(u8 kind) {
    u8 st = exit_confirm & EC_STATE;
    if (st == 0) {
        // The step onto the exit is never an answer.
        exit_confirm = (u8)(kind | EC_SHOWN);
        draw(0);
        sfx_play(SFX_TICK);
    } else if (st != EC_DISMISSED) {
        if (input_pressed & J_A) {
            if (st == EC_ARMED) {
                WY_REG = WY_HUD;
                exit_confirm = 0;
                return 1;
            }
            exit_confirm = (u8)(kind | EC_ARMED);
            draw(1);
            sfx_play(SFX_TICK);
        } else if (input_pressed & (kind ? 0xFF : (u8)~J_UP)) {
            // Pushing on into the gate is not a cancel; any other press is.
            // The prompt returns only after the hero steps off and back on.
            WY_REG = WY_HUD;
            exit_confirm = (u8)(kind | EC_DISMISSED);
        }
    }
    if ((exit_confirm & EC_STATE) != EC_DISMISSED) shop_buy_a_latch = 1;
    exit_confirm |= EC_SEEN;
    return 0;
}

u8 exit_confirm_door(void) BANKED {
    player.y = 0;
    if (!gate(0)) return 0;
    run_state_enter_from_world();
    return 1;
}

u8 exit_confirm_portal(u8 tx, u8 ty) BANKED {
    u8 from_world = run_state.world_mode;
    if (!from_world) {
        // A dungeon's own rift folds between its local rooms 2 and 8.
        u8 base = run_state_stage_start(run_state.bosses_beaten);
        u8 local = run_state_dungeon_local();
        run_state.room_counter = (u8)(base + ((local == 2) ? 8 : 2));
        return 0;
    }
    // Den and cave stairs are local detours with their own tell tiles; any
    // other portal on a dungeon-entrance field is its arch, which leaves
    // the Riftwild (the order riftwild_take_portal resolves them in).
    if (!(tx == SECRET_CAVE_TELL_X && ty == SECRET_CAVE_TELL_Y)
        && !(tx == RIFT_DEN_TELL_X && ty == RIFT_DEN_TELL_Y)
        && run_state.world_screen < ZELDA_WORLD_W * ZELDA_WORLD_H
        && zelda_overworlds[0].screen_grid[run_state.world_screen].kind
            == ZELDA_CELL_DUNGEON_ENTRANCE
        && !gate(EC_PORTAL)) return 0xFF;
    // Arches, cave/vault stairs, and den stairs (cold bank).
    riftwild_take_portal(tx, ty);
    return 1;
}

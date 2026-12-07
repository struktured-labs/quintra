#pragma bank 33
// Banks 1-31 are full; new files live in bank 32 and up.
//
// #282: leaving the village, or taking a Riftwild gate into a stage, no
// longer commits on contact. The hero is held at the exit and the room shows
// the destination with "A TWICE". The first A arms ("A AGAIN"), the second A
// leaves. B, START or SELECT, or stepping off cancels and keeps the hero
// where they are. The Riftwild gate back into the village never prompts:
// that walk leads to the safe area, not into a stage.

#include <gb/gb.h>

#include "audio/sfx.h"
#include "core/types.h"
#include "game/exit_confirm.h"
#include "game/loop.h"
#include "game/player.h"
#include "game/room.h"
#include "game/run_state.h"
#include "input/input.h"
#include "render/tiles.h"
#include "stages.h"

#define PROMPT_ROW_NAME  3
#define PROMPT_ROW_HINT  4

u8 exit_confirm_state;   // EXIT_CONFIRM_IDLE / _SHOWN / _ARMED
// Set every frame by the PyBoy sitecustomize hook so scripted routes keep
// committing on contact; test_exit_confirm.py opts out.
u8 exit_confirm_skip;
static u16 exit_confirm_frame;

static u8 glyph(char c) {
    switch (c) {
        case 'A': return BGT_AREA_A;  case 'B': return HUD_STATUS_B;
        case 'C': return HUD_STATUS_C; case 'D': return BGT_AREA_D;
        case 'E': return BGT_AREA_E;  case 'F': return BGT_AREA_F;
        case 'G': return BGT_AREA_G;  case 'H': return BGT_AREA_H;
        case 'I': return BGT_AREA_I;  case 'K': return BGT_AREA_K;
        case 'L': return BGT_AREA_L;  case 'M': return BGT_AREA_M;
        case 'N': return BGT_AREA_N;  case 'O': return BGT_AREA_O;
        case 'P': return BGT_AREA_P;  case 'R': return BGT_AREA_R;
        case 'S': return HUD_STATUS_S; case 'T': return BGT_AREA_T;
        case 'U': return HUD_STATUS_U; case 'V': return BGT_AREA_V;
        case 'W': return BGT_AREA_W;  case 'X': return HUD_STATUS_X;
        default:  return 0xFF;        // space, or a letter the room lacks
    }
}

static void draw_line(u8 row, const char *s) {
    static const u8 attr = BGPAL_DOOR;
    u8 len = 0, x, t;
    while (s[len]) ++len;
    if (len > 20) len = 20;
    x = (u8)((20 - len) >> 1);
    for (; *s && x < 20; ++s, ++x) {
        t = glyph(*s);
        if (t == 0xFF) continue;   // gaps show the floor beneath
        VBK_REG = 0;
        set_bkg_tiles(ROOM_BG_MAP_X(x), ROOM_BG_MAP_Y(row), 1, 1, &t);
        VBK_REG = 1;
        set_bkg_tiles(ROOM_BG_MAP_X(x), ROOM_BG_MAP_Y(row), 1, 1, &attr);
    }
    VBK_REG = 0;
}

static void clear_prompt(void) {
    exit_confirm_state = EXIT_CONFIRM_IDLE;
    tiles_stream_wide_row(PROMPT_ROW_NAME, ROOM_BG_MAP_Y(PROMPT_ROW_NAME));
    tiles_stream_wide_row(PROMPT_ROW_HINT, ROOM_BG_MAP_Y(PROMPT_ROW_HINT));
}

// Destination stage of run_state_enter_from_world(), or 0xFF when the walk
// leads into the village (no prompt).
static u8 destination_stage(void) {
    if (RUN_ROOM_IS_TOWN((u8)(run_state.room_counter + 1))) return 0xFF;
    return (u8)(run_state.bosses_beaten % N_STAGES);
}

// 1 = hold the hero at this exit this frame; 0 = let the exit commit.
static u8 confirm(u8 stage, u8 is_portal) {
    u8 fresh;
    if (exit_confirm_skip || stage == 0xFF) return 0;
    fresh = (exit_confirm_state == EXIT_CONFIRM_IDLE)
        || (u16)(loop_frame_counter - exit_confirm_frame) > 1;
    exit_confirm_frame = loop_frame_counter;
    if (fresh) {
        exit_confirm_state = EXIT_CONFIRM_SHOWN;
        draw_line(PROMPT_ROW_NAME, stage_names[stage]);
        draw_line(PROMPT_ROW_HINT, "A TWICE");
        sfx_play(SFX_TICK);
        return 1;
    }
    if (input_pressed & J_A) {
        if (exit_confirm_state == EXIT_CONFIRM_ARMED) {
            clear_prompt();
            return 0;
        }
        exit_confirm_state = EXIT_CONFIRM_ARMED;
        draw_line(PROMPT_ROW_HINT, "A AGAIN");
        sfx_play(SFX_TICK);
        return 1;
    }
    if (input_pressed & (J_B | J_START | J_SELECT)) {
        // Stay: step back off the exit so the prompt does not reopen.
        clear_prompt();
        if (is_portal) player.y = (ppos_t)(player.y + 12);
        else player.y = 6;
    }
    return 1;
}

// The village arrival square's north gate (room.c's town branch): hold on
// the prompt, or leave for the next stage. East/west are village streets and
// never reach this.
u8 run_state_leave_town(void) BANKED {
    if (confirm(destination_stage(), 0)) {
        if (exit_confirm_state != EXIT_CONFIRM_IDLE) player.y = 0;
        return 1;
    }
    run_state_enter_from_world();
    return 0;
}

// The Riftwild dungeon-entrance gate (riftwild_take_portal).
u8 exit_confirm_portal(void) BANKED {
    return confirm(destination_stage(), 1);
}

// Called while a prompt is up: stepping off the exit takes it down.
void exit_confirm_tick(void) BANKED {
    if ((u16)(loop_frame_counter - exit_confirm_frame) > 1) clear_prompt();
}

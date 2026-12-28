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
#include "game/riftwild_mission.h"
#include "game/player.h"
#include "game/room.h"
#include "game/run_state.h"
#include "game/warp_plan.h"
#include "input/input.h"
#include "render/tiles.h"
#include "stages.h"

// Provisional (Carmelo): a rift's prompt names the dungeon it leads to, so a
// careful reader sees the way back for what it is. 0: both only say "A RIFT".
#define RIFT_SAYS_WHERE  1

#define PROMPT_ROW_NAME  3
#define PROMPT_ROW_HINT  4

extern u8 attract_mute;   // intro.c; bit 1 is the test skip (see header)

u8 exit_confirm_state;   // phase (IDLE / SHOWN / ARMED) | TOUCHED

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
    if (stage == 0xFF) return 0;
    if (attract_mute & ATTRACT_MUTE_EXIT_SKIP) {
        // The test skip still pays the solve on the visible frame, so PyBoy
        // runs count the same black frames players see.
        if (warp_zones_on) warp_plan_gate();
        else if (is_portal) riftwild_gate_prepare_law_lock();
        return 0;
    }
    if (EXIT_CONFIRM_PHASE() == EXIT_CONFIRM_IDLE) {
        exit_confirm_state = EXIT_CONFIRM_SHOWN | EXIT_CONFIRM_TOUCHED;
        draw_line(PROMPT_ROW_NAME, (is_portal < 2u || RIFT_SAYS_WHERE) ? stage_names[stage] : "A RIFT");
        draw_line(PROMPT_ROW_HINT, "A TWICE");
        sfx_play(SFX_TICK);
        // Solve the next maze while the player reads the prompt (#1147):
        // the prompt is already on screen, and two A presses come later.
        if (warp_zones_on) warp_plan_gate();
        else if (is_portal) riftwild_gate_prepare_law_lock();
        return 1;
    }
    exit_confirm_state |= EXIT_CONFIRM_TOUCHED;
    if (input_pressed & J_A) {
        if (EXIT_CONFIRM_PHASE() == EXIT_CONFIRM_ARMED) {
            clear_prompt();
            return 0;
        }
        exit_confirm_state = EXIT_CONFIRM_ARMED | EXIT_CONFIRM_TOUCHED;
        draw_line(PROMPT_ROW_HINT, "A AGAIN");
        if (is_portal >= 2u && RIFT_SAYS_WHERE) {
            tiles_stream_wide_row(PROMPT_ROW_NAME, ROOM_BG_MAP_Y(PROMPT_ROW_NAME));
            draw_line(PROMPT_ROW_NAME, is_portal == 2u ? "SKIPS FARFOLD RELICS" : "YOU KEEP YOUR GEAR");
        }
        sfx_play(SFX_TICK);
        return 1;
    }
    if (input_pressed & (J_B | J_START | J_SELECT)) {
        // Stay: step back off the exit so the prompt does not reopen.
        clear_prompt();
        if (is_portal == 1u) player.y = (ppos_t)(player.y + 12);
        else if (!is_portal) player.y = 6;
    }
    return 1;
}

// The village arrival square's north gate (room.c's town branch): hold on
// the prompt, or leave for the next stage. East/west are village streets and
// never reach this.
u8 run_state_leave_town(void) BANKED {
    if (confirm(destination_stage(), 0)) {
        if (EXIT_CONFIRM_PHASE() != EXIT_CONFIRM_IDLE) player.y = 0;
        return 1;
    }
    run_state_enter_from_world();
    return 0;
}

// The Riftwild dungeon-entrance gate (riftwild_take_portal).
u8 exit_confirm_portal(void) BANKED {
    return confirm(destination_stage(), 1);
}

// A dungeon's own rift (#1926). A no leaves the hero standing where he is.
u8 exit_confirm_rift(u8 stage, u8 back) BANKED {
    return confirm(stage, back ? 3 : 2);
}

// Called each room frame while a prompt is up: a frame with no exit contact
// since the last tick means the hero stepped off, which takes it down.
void exit_confirm_tick(void) BANKED {
    if (exit_confirm_state & EXIT_CONFIRM_TOUCHED)
        exit_confirm_state &= (u8)~EXIT_CONFIRM_TOUCHED;
    else clear_prompt();
}

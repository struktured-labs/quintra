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

// Provisional (Carmelo): 0, both rifts only say "A RIFT", and what the hero heard
// of the clock is all that tells the way back. 1: the prompt names the dungeon it
// leads to, and what the trip costs.
#define RIFT_SAYS_WHERE  0

#define PROMPT_ROW_NAME  3
#define PROMPT_ROW_HINT  4

extern u8 attract_mute;   // intro.c; bit 1 is the test skip (see header)

u8 exit_confirm_state;   // phase (IDLE / SHOWN / ARMED) | TOUCHED

// Where the prompt stands, in room tiles. A gate's square is one screen; a rift
// lies anywhere in a court of 31 by 31, so its prompt goes where the camera is.
static u8 prompt_x, prompt_row;
#define PROMPT_IS_RIFT() (prompt_x & 0x80)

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
    u8 attr = BGPAL_DOOR;
    u8 len = 0, x, t, end;
    while (s[len]) ++len;
    // An unaligned camera shows 19 whole columns, not 20.
    end = PROMPT_IS_RIFT() ? 19 : 20;
    if (len > end) len = end;
    x = (u8)((u8)(end - len) >> 1);
    x = (u8)(x + (prompt_x & 0x7F));
    end = (u8)(end + (prompt_x & 0x7F));
    row = (u8)(row + prompt_row);
    for (; *s && x < end; ++s, ++x) {
        t = glyph(*s);
        attr = BGPAL_DOOR;
        if (*s == 'Y' && PROMPT_IS_RIFT()) { t = BGT_RIFT_Y; attr = BGPAL_DOOR | 0x08; }
        if (t == 0xFF) continue;   // gaps show the floor beneath
        VBK_REG = 0;
        set_bkg_tiles(ROOM_BG_MAP_X(x), ROOM_BG_MAP_Y(row), 1, 1, &t);
        VBK_REG = 1;
        set_bkg_tiles(ROOM_BG_MAP_X(x), ROOM_BG_MAP_Y(row), 1, 1, &attr);
    }
    VBK_REG = 0;
}

static void wipe_row(u8 row) {
    row = (u8)(row + prompt_row);
    tiles_stream_wide_row(row, ROOM_BG_MAP_Y(row));
}

static void clear_prompt(void) {
    exit_confirm_state = EXIT_CONFIRM_IDLE;
    wipe_row(PROMPT_ROW_NAME);
    wipe_row(PROMPT_ROW_HINT);
}

static void place_prompt(u8 rift) {
    prompt_x = prompt_row = 0;
    if (!rift) return;
    prompt_x = (u8)(0x80u | ((u8)(room_camera_x + 7u) >> 3));
    prompt_row = (u8)(room_camera_y + 7u) >> 3;
    // Rows 3 and 4 of the screen, or 11 and 12 when the hero is up there.
    if ((u8)((u8)(player.y >> 3) - prompt_row) < 6u) prompt_row = (u8)(prompt_row + 8u);
}

// Destination stage of run_state_enter_from_world(), or 0xFF when the walk
// leads into the village (no prompt).
static u8 destination_stage(void) {
    if (RUN_ROOM_IS_TOWN((u8)(run_state.room_counter + 1))) return 0xFF;
    return (u8)(run_state.bosses_beaten % N_STAGES);
}

// The first of the two presses.
static void arm(u8 is_portal) {
    exit_confirm_state = EXIT_CONFIRM_ARMED | EXIT_CONFIRM_TOUCHED;
    draw_line(PROMPT_ROW_HINT, "A AGAIN");
    if (is_portal >= 2u && RIFT_SAYS_WHERE) {
        wipe_row(PROMPT_ROW_NAME);
        draw_line(PROMPT_ROW_NAME, is_portal == 2u ? "FARFOLD RELICS LOST" : "YOU KEEP YOUR GEAR");
    }
    sfx_play(SFX_TICK);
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
        place_prompt(is_portal >= 2u);
        draw_line(PROMPT_ROW_NAME, (is_portal < 2u || RIFT_SAYS_WHERE) ? stage_names[stage] : "A RIFT");
        draw_line(PROMPT_ROW_HINT, "A TWICE");
        sfx_play(SFX_TICK);
        // Solve the next maze while the player reads the prompt (#1147):
        // the prompt is already on screen, and two A presses come later.
        if (warp_zones_on) { if (warp_plan_gate()) arm(is_portal); }
        else if (is_portal) riftwild_gate_prepare_law_lock();
        return 1;
    }
    exit_confirm_state |= EXIT_CONFIRM_TOUCHED;
    if (input_pressed & J_A) {
        if (EXIT_CONFIRM_PHASE() == EXIT_CONFIRM_ARMED) {
            clear_prompt();
            return 0;
        }
        arm(is_portal);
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

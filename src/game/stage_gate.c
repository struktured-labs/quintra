#pragma bank 33
// Stage gate confirm (#282). Walking into the village's north arch, or onto
// a Riftwild dungeon arch, used to commit to the next stage at once; a hero
// brushing the edge ended up in Frost Vault without meaning to. Now the
// transition holds and asks: the window says "A+A GO". The first A arms it
// ("AGAIN"), the second A goes. Any other press disarms it, and stepping
// off the gate cancels it, so the hero stays in the village.
//
// Residents still answer A first: an A with a speaker in reach is left for
// room.c's dialog check, so a resident beside the gate stays reachable.
#include <gb/gb.h>

#include "audio/sfx.h"
#include "core/types.h"
#include "game/attract.h"
#include "game/pickup.h"
#include "game/riftwild_den.h"
#include "game/secret_merchant.h"
#include "zelda_overworld.h"
#include "game/player.h"
#include "game/room.h"
#include "game/run_state.h"
#include "game/stage_gate.h"
#include "render/hud.h"
#include "render/tiles.h"

u8 stage_gate_state;

// Held at a locked doorway: stand the hero at the edge, and bump (sound +
// shake) at most every 20 frames. Lives here to keep bank 1 above its floor.
void room_hold_at_door(u8 dir, u8 sound, u8 shake_frames) BANKED {
    if (dir == DIR_N) player.y = 0;
    else if (dir == DIR_S) player.y = (ppos_t)(room_world_height - 16);
    else if (dir == DIR_W) player.x = 0;
    else player.x = (ppos_t)(room_world_width - 16);
    if (door_bump_cd == 0) {
        door_bump_cd = 20;
        sfx_play(sound);
        room_shake(1, shake_frames);
    }
}

// Still standing where the transition was asked: on the Riftwild arch tile,
// or at the village room's edge (the gate is the only walkable edge cell).
static u8 at_gate(void) {
    if (run_state.world_mode)
        return room_tile_at_px((i16)player.x + 8, (i16)player.y + 12)
            == BGT_PORTAL;
    // A stale question (a warp or death left it set) never follows the
    // hero out of the village's arrival screen.
    if (!RUN_ROOM_IS_TOWN(run_state.room_counter)
        || run_state.world_return_screen != TOWN_ARRIVAL) return 0;
    return player.y <= 0 || player.x <= 0
        || player.y >= (ppos_t)(room_world_height - 16)
        || player.x >= (ppos_t)(room_world_width - 16);
}

// The doorway side of an edge tile (bank 1 headroom moved it here).
u8 room_door_direction(u8 x, u8 y) BANKED {
    if (y == 0) return DIR_N;
    if (x == (u8)((room_world_width >> 3) - 1)) return DIR_E;
    if (y == (u8)((room_world_height >> 3) - 1)) return DIR_S;
    if (x == 0) return DIR_W;
    return DIR_NONE;
}

// Every Riftwild portal tile: a den stair first, then the authored arch,
// vault, and cave staircase fixtures (bank 1, then bank 24, now here).
void riftwild_take_portal(u8 tx, u8 ty) BANKED {
    const zelda_screen_t *cell;
    if (secret_cave_portal(tx, ty)) return;
    if (riftwild_den_portal(tx, ty)) return;
    cell = &zelda_overworlds[0].screen_grid[run_state.world_screen];
    if (cell->kind == ZELDA_CELL_DUNGEON_ENTRANCE) {
        // The arch commits to the next stage: ask for A twice (#282).
        // Held, world_screen stays put and stage_gate_state stays set.
        if (stage_gate_hold()) return;
        run_state_enter_from_world();
    } else if (cell->kind == ZELDA_CELL_VAULT) {
        run_state.world_screen =
            (u8)(run_state.world_return_screen & 0x3Fu);
    } else if (cell->stairs != ID_NONE_U8) {
        run_state.world_return_screen = (u8)(run_state.world_screen
            | (run_state.world_return_screen & RIFTWELL_USED_FLAG));
        run_state.world_screen = cell->stairs;
    }
}

u8 stage_gate_hold(void) BANKED {
    // Demos never wait, and neither do headless fixtures: the PyBoy harness
    // writes attract_mute = 1 (QUINTRA_KEEP_GATE=1 makes it 3, which still
    // mutes the intro but keeps this question for test_stage_gate).
    if (attract_demo || attract_mute == 1) return 0;
    if (stage_gate_state == STAGE_GATE_GO) {
        stage_gate_state = STAGE_GATE_IDLE;
        return 0;
    }
    if (stage_gate_state == STAGE_GATE_IDLE) {
        stage_gate_state = STAGE_GATE_ASKED;
        hud_show_gate(NW_GATE);
        sfx_play(SFX_TICK);
    }
    return 1;
}

u8 stage_gate_town_hold(u8 dir) BANKED {
    if (!RUN_ROOM_IS_TOWN(run_state.room_counter)
        || run_state.world_return_screen != TOWN_ARRIVAL
        || dir == DIR_E || dir == DIR_W || !stage_gate_hold()) return 0;
    // Stand at the arch, silently (room_hold_at_door's bump is for locks).
    if (dir == DIR_N) player.y = 0;
    else player.y = (ppos_t)(room_world_height - 16);
    return 1;
}

void stage_gate_input(u8 *keys, u8 *pressed_io) BANKED {
    u8 pressed = *pressed_io;
    u8 kind, topic;
    if ((pressed & J_A) && pickup_nearby_speaker(&kind, &topic)) {
        // Talk, never the A+B Oath: room.c's dialog check wants B up.
        *keys &= (u8)~J_B;
        *pressed_io &= (u8)~J_B;
        return;
    }
    *keys &= (u8)~(J_A | J_B);
    *pressed_io &= (u8)~(J_A | J_B);
    if (!at_gate()) {
        stage_gate_state = STAGE_GATE_IDLE;
        hud_show_gate(0xFF);
        return;
    }
    if (pressed & J_A) {
        if (stage_gate_state == STAGE_GATE_ARMED) {
            stage_gate_state = STAGE_GATE_GO;
            hud_show_gate(0xFF);
            return;
        }
        stage_gate_state = STAGE_GATE_ARMED;
        hud_show_gate(NW_AGAIN);
        sfx_play(SFX_TICK);
        return;
    }
    // Anything but A (or holding into the gate) disarms: A, B is a "no".
    if ((pressed & (u8)~J_UP) && stage_gate_state == STAGE_GATE_ARMED) {
        stage_gate_state = STAGE_GATE_ASKED;
        hud_show_gate(NW_GATE);
        return;
    }
    // Keep the question up while the hero waits at the gate.
    if (!hud_notice_ticks)
        hud_show_gate(stage_gate_state == STAGE_GATE_ARMED
            ? NW_AGAIN : NW_GATE);
}

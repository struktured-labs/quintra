#pragma bank 11

#include <gb/gb.h>

#include "core/types.h"
#include "game/player.h"
#include "game/room.h"
#include "render/tiles.h"

extern u8 player_penta_aim;

// Cold powered-form OAM helper: paid only during the 18-second convergence,
// keeping the always-hot room bank comfortably below its emergency floor.
// slot: the hero-dir slot of the drawn view (HERO_POSE_SLOT), base: its first
// tile, how: hero_pose bits 8..9 (bit 0 mirror for west, bit 1 side view).
// Front and back views step by swapping and mirroring the lower strip; side
// views stride then pass (strip, then the idle feet), mirrored whole for west.
void room_draw_ascended_walk_lower(u8 slot, u8 frame, u8 prop, u8 base, u8 how) BANKED {
    u8 step = (u8)(SPR_CLASS_ASCENDED_STEP_BASE + (u8)(slot * 2));
    u8 flip = how & 1u;
    if (how & 2u) {
        u8 t = (frame & 0x08) ? step : (u8)(base + 2);
        set_sprite_tile(2, (u8)(t + flip));
        set_sprite_tile(3, (u8)(t + (flip ^ 1u)));
        set_sprite_prop(2, prop);
        set_sprite_prop(3, prop);
    } else if (frame & 0x08) {
        set_sprite_tile(2, (u8)(step + 1));
        set_sprite_tile(3, step);
        set_sprite_prop(2, (u8)(prop | S_FLIPX));
        set_sprite_prop(3, (u8)(prop | S_FLIPX));
    } else {
        set_sprite_tile(2, step);
        set_sprite_tile(3, (u8)(step + 1));
        set_sprite_prop(2, prop);
        set_sprite_prop(3, prop);
    }
}

// Called only for a non-neutral pad.
static u8 pad_dir8(u8 keys) {
    if (keys & J_UP) {
        if (keys & J_RIGHT) return 1;
        if (keys & J_LEFT) return 7;
        return 0;
    }
    if (keys & J_DOWN) {
        if (keys & J_RIGHT) return 3;
        if (keys & J_LEFT) return 5;
        return 4;
    }
    if (keys & J_RIGHT) return 2;
    return 6;
}

extern u8 aim_release_grace;

void room_update_aim(u8 pad) BANKED {
    u8 n = pad_dir8(pad);
    // Hold Aim ignores a trailing contact for four input passes.
    if (n & 1) aim_release_grace = 5;
    else if (aim_release_grace) aim_release_grace--;
    if (player_penta_aim && aim_release_grace && (player_aim_dir & 1)
        && (n == (u8)((player_aim_dir - 1) & 7)
            || n == (u8)((player_aim_dir + 1) & 7))) return;
    player_aim_dir = n;
}

u8 room_input_dir8(u8 keys, u8 facing) BANKED {
    // room_tick has already filtered this sample. Reading the raw pad
    // first would aim a shot along the last contact of a diagonal while
    // Hold Aim still remembers the diagonal (#2012).
    if (player_penta_aim) return (u8)(player_aim_dir & 7);
    if (keys & (J_LEFT | J_RIGHT | J_UP | J_DOWN)) return pad_dir8(keys);
    // Classic falls back to the last cardinal when the pad is up.
    switch (facing) {
        case FACE_N: return 0;
        case FACE_E: return 2;
        case FACE_W: return 6;
        default: return 4;
    }
}

#pragma bank 35
// Hero walk views: which slot and mirroring draw the active hero for its
// facing. See hero_dir.h for the slot layout.
#include <gb/gb.h>
#include "core/types.h"
#include "game/hero_dir.h"
#include "game/player.h"
#include "game/room.h"
#include "render/tiles.h"

// Rank of `view` for class_id: 0 native, then front heroes add side (1) and
// up (2), profile heroes add down (1) and up (2). Must agree with
// HERO_EXTRA_VIEWS in tools/crates/quintra-assets/src/hero_dirs.rs.
static u8 hero_dir_rank(u8 profile, u8 view) {
    if (view == HERO_VIEW_UP) return 2;
    if (profile) return view == HERO_VIEW_SIDE ? 0 : 1;
    return view == HERO_VIEW_DOWN ? 0 : 1;
}

// Solmar's pose: his side view (rank 1, mirrored west) and back view (rank 2)
// sit in his attack hero's extra-view slots (solmar_art_load); the front is
// rank 0. Only the walk bands turn: his Convergence form, hurt and claim keep
// the front view, unflipped.
static u16 solmar_pose(u8 band, u8 class_id, u8 directional, u8 west) {
    u8 rank = 0;
    u8 side = 0;
    if (directional && band != SPR_CLASS_ASCENDED_BASE) {
        if (player.facing == FACE_N) rank = 2;
        else if (player.facing != FACE_S) rank = 1, side = 1;
    }
    return (u16)((u16)(side & west) << 8) | (u16)((u16)side << 9)
        | (u8)(band + (u8)(hero_dir_slot(class_id, rank) * SPR_CLASS_STRIDE));
}

u16 hero_pose(u8 band) BANKED {
    u8 class_id = (player.class_id < 5) ? player.class_id : 0;
    u8 bit = (u8)(1u << class_id);
    u8 profile = (bit & HERO_PROFILE_MASK) ? 1 : 0;
    u8 west = player.facing == FACE_W;
    u8 directional = band == SPR_CLASS_WALK_A_BASE
        || band == SPR_CLASS_WALK_B_BASE
        || band == SPR_CLASS_ASCENDED_BASE
        || (band == SPR_CLASS_BASE && !room_major_reward_pending);
    u8 rank = 0;
    u8 flip;
    u8 side = 0;
    // Solmar (#1302) draws front-first whatever attack he carries; his own
    // function, so the five heroes' path is exactly what it was (the
    // balance-bot contracts are sensitive to its cycle count).
    if (PLAYER_IS_SOLMAR)
        return solmar_pose(band, class_id, directional, west);
    if (directional) {
        u8 view = player.facing == FACE_N ? HERO_VIEW_UP
            : player.facing == FACE_S ? HERO_VIEW_DOWN : HERO_VIEW_SIDE;
        rank = hero_dir_rank(profile, view);
        side = view == HERO_VIEW_SIDE;
        flip = (west && (bit & (band == SPR_CLASS_ASCENDED_BASE
            ? HERO_ASC_SIDE_ART_MASK : HERO_SIDE_ART_MASK))) ? 1 : 0;
    } else {
        // Hurt and claim have only the native view: mirror it west only
        // when that view is a profile.
        flip = (west && profile) ? 1 : 0;
    }
    return (u16)((u16)flip << 8) | (u16)((u16)side << 9)
        | (u8)(band + (u8)(hero_dir_slot(class_id, rank) * SPR_CLASS_STRIDE));
}

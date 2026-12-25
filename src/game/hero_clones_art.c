#pragma bank 61
// Hero Clones (#1826): their look, a pale ghost of the hero.
//
// They wear the hero's own OBJ palette (slot 1), so gear hues and Solmar's
// colours come along and no other palette slot is touched. What makes them
// ghosts is the art: the hero's walk tiles as they stand in VRAM, one colour
// index paler. The dark outline takes the body colour and the body takes the
// pale accent. An accent of another hue would paint a stranger (Vespine's
// orange, Solmar's rose, Sauran's last-tier gold): there the outline is left
// out instead.
//
// In a room each walk band holds the hero's three views in class slots
// +0..+2 (hero_dir.h); slots +3 and +4 are free in the idle and both stride
// bands. That is 24 tiles: view v goes to band v, stride beat b to slot 3 + b.
#include <gb/gb.h>
#include "core/types.h"
#include "game/hero_clones.h"
#include "game/hero_dir.h"
#include "game/player.h"
#include "game/room.h"
#include "render/tiles.h"

u8 hero_clones_art;
u8 hero_clones_look[2][4];

static u8 ghost(u8 rank, u8 beat) {
    static const u8 bands[3] = { SPR_CLASS_BASE, SPR_CLASS_WALK_A_BASE,
        SPR_CLASS_WALK_B_BASE };
    u8 slot = (u8)((player.class_id < 5 ? player.class_id : 0) + 3 + beat);
    if (slot >= 5) slot -= 5;
    return (u8)(bands[rank] + (u8)(slot << 2));
}

static void one(void) {
    u8 buf[16];
    u8 n = hero_clones_art, view = (u8)(n >> 3), beat = (u8)((n >> 2) & 1), k;
    u8 class_id = player.class_id < 5 ? player.class_id : 0;
    u8 bare = PLAYER_IS_SOLMAR || class_id == 4
        || (class_id == 1 && room_appearance_tier >= 3);
    get_sprite_data((u8)((beat ? SPR_CLASS_WALK_B_BASE : SPR_CLASS_WALK_A_BASE)
        + (u8)(hero_dir_slot(class_id, view) << 2) + (n & 3)), 1, buf);
    for (k = 0; k < 16; k += 2) {
        u8 lo = buf[k], hi = buf[k + 1];
        if (bare) buf[k + 1] = lo & hi;             // 1, 3 stay, 2 goes
        else { buf[k] = lo | hi; buf[k + 1] = lo; } // 1 -> 3, 2 -> 1
    }
    set_sprite_data((u8)(ghost(view, beat) + (n & 3)), 1, buf);
    hero_clones_art = (u8)(n + 1);
}

// Which of the hero's three views each facing takes (hero_pose reads
// player.facing), once: asking for every clone drawn cost a build two far
// calls each.
static void looks(void) {
    u8 keep = player.facing, f;
    u8 own = (u8)(player.class_id < 5 ? player.class_id << 2 : 0);
    for (f = 0; f < 4; ++f) {
        u16 pose;
        u8 t;
        player.facing = f;
        pose = hero_pose(SPR_CLASS_WALK_A_BASE);
        t = (u8)(HERO_POSE_TILE(pose) - SPR_CLASS_WALK_A_BASE);
        t = (u8)((u8)(t < own ? t + 20 - own : t - own) >> 2);
        hero_clones_look[0][f] = (u8)(ghost(t, 0) | HERO_POSE_FLIP(pose));
        hero_clones_look[1][f] = (u8)(ghost(t, 1) | HERO_POSE_FLIP(pose));
    }
    player.facing = keep;
}

void hero_clones_art_step(void) BANKED {
    VBK_REG = 0;
    one();
    one();
    if (hero_clones_art >= HERO_CLONES_ART_TILES) looks();
}

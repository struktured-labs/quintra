#pragma bank 61   /* pinned: made room in 56 for keyhall_room.c */
#include <gb/gb.h>
#include "core/types.h"
#include "game/entity.h"
#include "game/hero_clones.h"
#include "game/hero_dir.h"
#include "game/player.h"
#include "game/projectile.h"
#include "game/room.h"
#include "render/class_palettes.h"
#include "render/tiles.h"

// Indexed by hero, then base / marked / crested; after them each hero's lower
// tiles, for the Compass. In a room the lower tiles retain the original
// footwork. Hurt, claim and Convergence own their own poses.
static const u8 tops[] = {
#include "gear_tiles.inc"
};

void gear_art_load(u8 tier, u8 portrait) BANKED {
    u8 slot = player.class_id < 5 ? player.class_id : 0;
    u8 hero = PLAYER_IS_SOLMAR ? SOLMAR_LOOK : slot;
    u8 style = tier >= 2 ? tier - 1 : 0;
    const u8 *tiles = tops + ((u16)hero * 3 + style) * 288u;
    u8 rank;
    hero_clones_art = 0;                 // the clones copy these tops
    VBK_REG = 0;
    for (rank = 0; rank < 3; ++rank) {
        u8 off = (u8)(hero_dir_slot(slot, rank) * SPR_CLASS_STRIDE);
        if (portrait || rank || !room_major_reward_pending)
            set_sprite_data(off, 2, tiles);
        if (portrait) return;
        set_sprite_data((u8)(SPR_CLASS_WALK_A_BASE + off), 2, tiles + 32);
        set_sprite_data((u8)(SPR_CLASS_WALK_B_BASE + off), 2, tiles + 64);
        tiles += 96;
    }
}

// The hero for the Compass's 16x16 node (#1975), straight from the cartridge:
// the page is built with the LCD on, behind lcd_veil, and must not take the
// hero from VRAM, where a claim pose or a plain read can spoil it.
#define TOPS_BYTES (6u * 3u * 288u)
void map_hero_load(void) BANKED {
    u8 hero = PLAYER_IS_SOLMAR ? SOLMAR_LOOK
        : player.class_id < 5 ? player.class_id : 0;
    u8 style = room_appearance_tier >= 2 ? room_appearance_tier - 1 : 0;
    VBK_REG = 0;
    set_bkg_data(BGT_MAP_BIG_HERE, 2, tops + ((u16)hero * 3 + style) * 288u);
    set_bkg_data(BGT_MAP_BIG_HERE + 2, 2, tops + TOPS_BYTES + ((u16)hero << 5));
}

// Two rising glints use the existing moving FX path, with no new tiles
// or persistent entities. A full room may omit either one.
static void glint(i16 x, i16 y, u8 life) {
    u8 f = fx_spawn(SPR_FX_IMPACT, 5, x, y, life);
    if (f == 0xFF) return;
    entities[f].ai_data[6] = PROJ_AUX_BEAM_TRAIL;
    entities[f].vy = -1;
}

void gear_sparks(void) BANKED {
    glint(player.x - 5, player.y + 6, 16);
    glint(player.x + 13, player.y + 12, 22);
}

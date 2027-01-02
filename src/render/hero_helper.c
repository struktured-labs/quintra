#pragma bank 66   /* roomy; banks 1-63 are full or nearly so */
// The helper hero (#1927): the Road Echo a run can dig up is one of the other
// heroes, as they look today, and Hero Clones' icon is the hero in play.
#include <gb/gb.h>

#include "core/types.h"
#include "game/player.h"
#include "game/run_state.h"
#include "render/hero_helper.h"
#include "render/tiles.h"

BANKREF(hero_helper_who)

static const u8 helper[5][128] = {
#include "render/hero_helper_gen.inc"
};

// scripts/gen_map_hero_icons.py: the Compass's YOU mark and Hero Clones' icon.
static const u8 hero_mini[6][16] = {
    { 0x00, 0x81, 0x00, 0xC3, 0x7E, 0x81, 0x7E, 0xA5, 0x7E, 0x81, 0x3C, 0x42, 0x24, 0x5A, 0x00, 0x66 }, // wolfkin
    { 0x00, 0x30, 0x30, 0x48, 0x38, 0x56, 0x3E, 0x41, 0x3C, 0xC2, 0x5C, 0xA2, 0x14, 0x6A, 0x00, 0x1B }, // sauran
    { 0x00, 0x38, 0x38, 0x44, 0x38, 0x57, 0x3E, 0x43, 0x38, 0x46, 0x7C, 0x82, 0x28, 0x54, 0x00, 0x6C }, // corvin
    { 0x00, 0x18, 0x18, 0x3C, 0x18, 0x66, 0x7E, 0x95, 0x7E, 0x81, 0x3C, 0x42, 0x24, 0x5A, 0x00, 0x66 }, // picsean
    { 0x00, 0x42, 0x00, 0x24, 0x18, 0x24, 0xBD, 0xDB, 0xFF, 0xC3, 0x3C, 0x5A, 0x18, 0x24, 0x00, 0x18 }, // vespine
    { 0x00, 0x18, 0x18, 0x66, 0x7E, 0xA5, 0x7E, 0x81, 0x3C, 0x42, 0x7E, 0x81, 0x24, 0x5B, 0x00, 0x66 }, // solmar
};

u8 hero_helper_who(void) BANKED {
    u8 mix = (u8)run_state.run_seed;
    mix ^= (u8)(run_state.run_seed >> 16);
    mix = (u8)((mix ^ (mix >> 4) ^ (mix >> 2)) & 3u);
    // One of the four who are not played. Solmar meets any but Vespine: his
    // attack hero can change in a run, and his helper must not.
    if (!PLAYER_IS_SOLMAR && mix >= player.class_id) ++mix;
    return mix;
}

// No colour slot is free in a room: each helper wears the shared one nearest
// their own (gold, green, blue, blue, gold). Not the stage's own colour for
// Corvin: it is shaded the other way round, a dark body in a bright outline.
u8 hero_helper_palette(void) BANKED {
    static const u8 pal[5] = { 5, 7, 3, 3, 5 };
    u8 p = pal[hero_helper_who()];
    // A Colossus room, live or cleared, lends OBJ 3 to the boss shots' violet
    // (room_music.c): the blue helpers and their shots turned purple and read
    // as the boss's own (#2080). There they wear 0, the bone whites.
    if (p == 3 && !run_state.world_mode
        && (run_state_is_boss_room() || run_state_was_cleared_boss())) p = 0;
    return p;
}

void hero_helper_step(u8 beat) BANKED {
    const u8 *p = helper[hero_helper_who()];
    VBK_REG = 0;
    set_sprite_data(SPR_COMPANION_WALK_A + 2, 2, p + 32 + ((u8)beat << 5));
}

// Hero `who` standing, four tiles of OBJ bank 1 (the duel's ghost, #1915).
void hero_helper_ghost(u8 who, u8 tile) BANKED {
    VBK_REG = 1;
    set_sprite_data(tile, 4, helper[who]);
    VBK_REG = 0;
}

static const u8 *my_mini(void) {
    return hero_mini[PLAYER_IS_SOLMAR ? 5u : player.class_id < 5 ? player.class_id : 0];
}

// The Compass's one-tile YOU mark.
void map_hero_mini_load(void) BANKED {
    VBK_REG = 0;
    set_bkg_data(BGT_MAP_HERE, 1, my_mini());
}

void tiles_load_companion_sprite(void) BANKED {
    VBK_REG = 0;
    set_sprite_data(SPR_COMPANION_WALK_A, 4, helper[hero_helper_who()]);
    set_sprite_data(SPR_HERO_CLONES_ICON, 1, my_mini());
}

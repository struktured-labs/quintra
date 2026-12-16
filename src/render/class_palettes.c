#pragma bank 7

#include "game/player.h"
#include "render/solmar_art.h"
#include <gb/gb.h>
#include <string.h>

#include "core/types.h"
#include "render/class_palettes.h"
#include "render/palette.h"

// Sprite art draws body in color 1, details in 2, accents in 3.
const u16 class_obj_palettes[5][4] = {
    // Wolfkin — warm tan / brown
    { BGR555(0,0,0), BGR555(28,22,14), BGR555(14, 8, 4), BGR555(30,28,20) },
    // Sauran — scale green
    { BGR555(0,0,0), BGR555(10,24, 8), BGR555( 4,12, 4), BGR555(24,30,12) },
    // Corvin — violet-black crow
    { BGR555(0,0,0), BGR555(14,10,22), BGR555( 6, 4,12), BGR555(26,24,30) },
    // Picsean — river blue
    { BGR555(0,0,0), BGR555(10,20,28), BGR555( 4, 8,18), BGR555(20,30,30) },
    // Vespine — hornet yellow / amber
    { BGR555(0,0,0), BGR555(30,26, 6), BGR555(12,10, 2), BGR555(30,14, 4) },
};

// Run-earned equipment colors deliberately echo the immediately readable
// Blue Ring / Red Ring language without erasing each vessel's accent color.
// Tier 3 is a shared pearl-gold champion state distinct from the temporary
// full-sprite Spirit Convergence transformation.
const u16 class_obj_upgrade_palettes[5][3][4] = {
    { // Wolfkin: tan accent survives the blue/red armor
        { BGR555(0,0,0), BGR555( 8,17,30), BGR555( 3, 7,17), BGR555(30,23,13) },
        { BGR555(0,0,0), BGR555(29, 8, 7), BGR555(13, 3, 3), BGR555(31,22,10) },
        { BGR555(0,0,0), BGR555(30,30,27), BGR555(18,14, 7), BGR555(31,25, 7) },
    },
    { // Sauran: lime scale accent
        { BGR555(0,0,0), BGR555( 7,18,29), BGR555( 3, 8,16), BGR555(18,30,10) },
        { BGR555(0,0,0), BGR555(28, 7, 6), BGR555(12, 3, 3), BGR555(19,30, 9) },
        { BGR555(0,0,0), BGR555(29,30,25), BGR555(12,18, 7), BGR555(30,25, 6) },
    },
    { // Corvin: violet feather accent
        { BGR555(0,0,0), BGR555( 8,15,28), BGR555( 3, 5,14), BGR555(25,18,31) },
        { BGR555(0,0,0), BGR555(27, 6, 8), BGR555(11, 2, 5), BGR555(26,18,31) },
        { BGR555(0,0,0), BGR555(29,29,31), BGR555(14,10,19), BGR555(31,24, 8) },
    },
    { // Picsean: cyan river accent
        { BGR555(0,0,0), BGR555( 6,17,30), BGR555( 2, 7,17), BGR555(15,30,31) },
        { BGR555(0,0,0), BGR555(28, 7, 8), BGR555(12, 2, 4), BGR555(14,29,31) },
        { BGR555(0,0,0), BGR555(29,31,31), BGR555( 8,15,20), BGR555(31,25, 7) },
    },
    { // Vespine: amber hornet accent
        { BGR555(0,0,0), BGR555( 8,17,29), BGR555( 3, 7,15), BGR555(31,24, 5) },
        { BGR555(0,0,0), BGR555(29, 7, 5), BGR555(13, 3, 2), BGR555(31,23, 4) },
        { BGR555(0,0,0), BGR555(31,30,24), BGR555(17,12, 3), BGR555(31,24, 4) },
    },
};

const u16 weapon_obj_palettes[N_WEAPON_OBJ_PALETTES][4] = {
    // Spirit/ranged shots
    { BGR555(0,0,0), BGR555(31,24, 0), BGR555(28,16, 0), BGR555(31,31, 4) },
    // Steel blade / natural spike
    { BGR555(0,0,0), BGR555(24,26,29), BGR555( 8,10,14), BGR555(31,31,31) },
    // Rift Flail
    { BGR555(0,0,0), BGR555(24, 8,30), BGR555( 9, 3,15), BGR555(31,19, 5) },
    // Astral Spear
    { BGR555(0,0,0), BGR555( 8,27,31), BGR555( 3,10,18), BGR555(31,27, 8) },
    // Starter attacks keep their class colour (#508): Sauran's Tail Spike
    // and Vespine's Stinger no longer read as Wolfkin's steel, and Corvin's
    // Feather Shuriken and Picsean's Bubble Bolt no longer share one yellow.
    // Sauran Tail Spike: moss and bone
    { BGR555(0,0,0), BGR555(16,28, 8), BGR555( 5,13, 3), BGR555(29,31,22) },
    // Corvin Feather Shuriken: violet quill
    { BGR555(0,0,0), BGR555(22,14,31), BGR555( 9, 4,17), BGR555(31,29,31) },
    // Picsean Bubble Bolt: sea foam
    { BGR555(0,0,0), BGR555(10,28,31), BGR555( 2,12,21), BGR555(28,31,31) },
    // Vespine Stinger: ember orange (Sauran already owns green)
    { BGR555(0,0,0), BGR555(31,15, 3), BGR555(14, 4, 1), BGR555(31,29,14) },
    // Claw Sword forms (#210); Fangclaw keeps the steel row above.
    // Rendclaw: crimson
    { BGR555(0,0,0), BGR555(30, 7, 7), BGR555(12, 2, 3), BGR555(31,24,22) },
    // Shardclaw: bone white
    { BGR555(0,0,0), BGR555(27,27,22), BGR555(12,12, 9), BGR555(31,31,31) },
    // Reapclaw: dark brown
    { BGR555(0,0,0), BGR555(19,11, 5), BGR555( 7, 4, 2), BGR555(29,21,11) },
};

// Solmar (#1302) has no class row: SOLMAR_LOOK names his colours, from his art
// (solmar_art.h). The current hero's loaders below use them
// whenever the player is Solmar; the title's five spirits never ask for 5.
static const u16 solmar_obj_palette[4] = SOLMAR_OBJ_PALETTE;
static const u16 solmar_tier_palettes[3][4] = SOLMAR_OBJ_TIER_PALETTES;

static void solmar_colours(u16 *dst) {
    memcpy(dst, solmar_obj_palette, 8);
}

void class_palette_load_obj(u8 slot, u8 class_id) BANKED {
    if (class_id == SOLMAR_LOOK || PLAYER_IS_SOLMAR) {
        solmar_colours(obj_pal_cache[slot & 7]);
        palette_obj_load(slot, obj_pal_cache[slot & 7]);
        return;
    }
    palette_obj_load(slot, class_obj_palettes[class_id < 5 ? class_id : 0]);
}

void class_palette_cache_obj(u8 slot, u8 class_id) BANKED {
    if (class_id == SOLMAR_LOOK) {
        solmar_colours(obj_pal_cache[slot & 7]);
        return;
    }
    // One library copy. The open-coded loop was 101 bytes and put bank 7
    // under the 256-byte floor (249 free).
    if (class_id >= 5) class_id = 0;
    memcpy(obj_pal_cache[slot & 7], class_obj_palettes[class_id], 8);
}

// The hero's in-run look: class body (tier 0) or an earned equipment tier on
// OBJ 1, weapon on OBJ 2. The tables live in this bank, so callers in other
// banks must come through here; reading them directly from bank 23 loaded
// whatever bank 23 holds at the same offsets (#347).
// OBJ 1 is mirrored into obj_pal_cache[1]: the stage map's hero icon is
// coloured from that cache, which otherwise still holds the title's spirit 0
// (Wolfkin) after a CONTINUE, or the bare class colours once a tier is
// earned (#427).
void class_palette_load_hero(u8 class_id, u8 tier, u8 weapon_kind) BANKED {
    const u16 *body;
    if (class_id >= 5) class_id = 0;
    if (PLAYER_IS_SOLMAR) {
        // Solmar's own colours, and his own gear tiers (#1302).
        body = tier ? solmar_tier_palettes[tier - 1] : solmar_obj_palette;
    } else {
        body = tier
            ? class_obj_upgrade_palettes[class_id][tier - 1]
            : class_obj_palettes[class_id];
    }
    memcpy(obj_pal_cache[1], body, 8);
    palette_obj_load(1, obj_pal_cache[1]);
    palette_obj_load(2, weapon_obj_palettes[weapon_kind]);
}

// Per-class OBJ palettes — shared by class_select preview + in-run player.
#ifndef QUINTRA_RENDER_CLASS_PALETTES_H
#define QUINTRA_RENDER_CLASS_PALETTES_H

#include <gb/gb.h>
#include "core/types.h"

// [class_id][color 0-3]; color 0 = transparent.
extern const u16 class_obj_palettes[5][4];
// Three earned colour ramps in the hero's own hue.
void gear_art_load(u8 tier, u8 portrait) BANKED;
void gear_sparks(void) BANKED;
// The Compass's hero, from the cartridge (#1975): node (gear_art.c), YOU mark (hero_helper.c).
void map_hero_load(void) BANKED;
void map_hero_mini_load(void) BANKED;
extern const u16 class_obj_upgrade_palettes[5][3][4];
// Primary-attack palettes: spirit/ranged, steel, Rift Flail, Astral Spear.
#define N_WEAPON_OBJ_PALETTES 11
extern const u16 weapon_obj_palettes[N_WEAPON_OBJ_PALETTES][4];
void class_palette_load_obj(u8 slot, u8 class_id) BANKED;
void class_palette_cache_obj(u8 slot, u8 class_id) BANKED;
// OBJ 1 = class body (tier 0) or upgrade tier 1..3, OBJ 2 = weapon palette.
// The tables are bank 7 data: code in any other bank must use this.
void class_palette_load_hero(u8 class_id, u8 tier, u8 weapon_kind) BANKED;

#endif

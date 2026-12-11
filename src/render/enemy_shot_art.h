#ifndef QUINTRA_RENDER_ENEMY_SHOT_ART_H
#define QUINTRA_RENDER_ENEMY_SHOT_ART_H

#include <gb/gb.h>
#include "core/types.h"
#include "render/tiles.h"

// Enemy shot shapes (#508). The one switch: 0 restores the shared capsule
// everywhere (no tile is loaded and every hostile shot draws SPR_BULLET_B).
#define ESHOT_SHAPES 1

#define ESHOT_TILE        10u     // OBJ VRAM bank 1, borrowed from the Basilisk
#define ESHOT_TILE_COUNT   9u     // one per stage theme: tiles 10-18
#define ESHOT_PAL_PLAIN    3u     // the hostile palette, bank 0
#define ESHOT_PAL_SHAPE (ESHOT_PAL_PLAIN | 0x08u)   // same palette, bank 1

// What a new hostile shot draws with: a shape tile (10-18, VRAM bank 1) or
// the capsule (bank 0). One byte: the WRAM stack floor has one to spare.
// Any later palette write keeps bit 3 (the VRAM bank) so the shape survives.
extern u8 eshot_tile;
#define ESHOT_PAL() ((u8)(eshot_tile < (u8)(ESHOT_TILE + ESHOT_TILE_COUNT) \
    ? ESHOT_PAL_SHAPE : ESHOT_PAL_PLAIN))

// Back to the capsule: a Basilisk load is overwriting tiles 10-25.
#define eshot_shapes_off() (eshot_tile = SPR_BULLET_B)

// Room entry (new_monsters_post_spawn): load the shapes unless a Basilisk
// tier owns the tiles (basilisk_art is bas_art_have: 1-3 tier, 4 blast).
void eshot_room_enter(u8 basilisk_art) BANKED;

#endif

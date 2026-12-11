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

// What hostile shots draw this room: a shape tile (10-18, VRAM bank 1) or
// the capsule (bank 0). One byte: the WRAM stack floor had one to spare.
//
// Shots still spawn as the capsule with a plain palette, so every caller
// that recolours a fresh shot stays correct. projectile_update_hostile
// turns a capsule or shape into eshot_tile each frame and sets or clears
// the palette's VRAM-bank bit to match (ESHOT_SYNC), so a shape can never
// draw from the wrong bank for more than the frame a palette is rewritten.
extern u8 eshot_tile;
#define ESHOT_IS_SHAPE_TILE(t) ((u8)((t) - ESHOT_TILE) < ESHOT_TILE_COUNT)
// A hostile shot turning into a player shot (Thorn Mirror, Mirror Shard)
// animates bank-0 capsule tiles from the next frame: give it one now.
#define ESHOT_UNSHAPE(e) do { if (ESHOT_IS_SHAPE_TILE((e)->sprite_tile)) { \
    (e)->sprite_tile = SPR_BULLET_B; (e)->palette &= (u8)~0x08u; } } while (0)

// Back to the capsule: a Basilisk load is overwriting tiles 10-25.
#define eshot_shapes_off() (eshot_tile = SPR_BULLET_B)

// Hero shot shapes (#508): Corvin's Feather Shuriken and Picsean's Bubble
// Bolt, two frames each, in OBJ VRAM bank 1 tiles 19-22 (also Basilisk
// fire-pose tiles). They load and drop with the enemy shapes, so they are
// on exactly when those are: no state of their own. Off switch: HSHOT_SHAPES.
#define HSHOT_SHAPES 1
#define HSHOT_TILE        19u
#define HSHOT_TILE_COUNT   4u
#define HSHOT_STAR        19u     // + 0/1: the spinning shuriken
#define HSHOT_BUBBLE      21u     // + 0/1: the wobbling bubble
#define HSHOT_ON()        (HSHOT_SHAPES && ESHOT_IS_SHAPE_TILE(eshot_tile))

// Room entry (new_monsters_post_spawn): load the shapes unless a Basilisk
// tier owns the tiles (basilisk_art is bas_art_have: 1-3 tier, 4 blast).
void eshot_room_enter(u8 basilisk_art) BANKED;

#endif

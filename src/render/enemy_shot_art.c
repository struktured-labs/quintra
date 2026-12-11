#pragma bank 34
// Banks 1-31 are full; new files live in bank 32 and up (35 is full too).
//
// Enemy shot shapes (#508; docs/obj-slot-audit-2026-12-11.md). One 8x8
// shape per dungeon theme in OBJ VRAM bank 1, tiles 10-18. Those tiles
// belong to the Basilisk's fire pose (basilisk_art.c), so they are loaded
// on every room entry that has no Basilisk art in it. A Basilisk room keeps
// the shared capsule (SPR_BULLET_B). Same 6x6 footprint and hostile palette
// as the capsule: only the silhouette changes. Off switch: ESHOT_SHAPES in
// enemy_shot_art.h.

#include <gb/gb.h>
#include "core/types.h"
#include "game/run_state.h"
#include "render/enemy_shot_art.h"
#include "render/tiles.h"

u8 eshot_tile = SPR_BULLET_B;

// Colour 1 rim, 3 core, 2 mid. One per stage, bosses_beaten % 9.
static const u8 eshot_art[ESHOT_TILE_COUNT * 16] = {
    // Crystal Caverns: crystal shard
    //      1    
    //     131   
    //     131   
    //    13231  
    //    13231  
    //     131   
    //     131   
    //      1    
    0x10, 0x00, 0x38, 0x10, 0x38, 0x10, 0x6C, 0x38, 0x6C, 0x38, 0x38, 0x10, 0x38, 0x10, 0x10, 0x00,
    // Verdant Hollow: thorn seed
    //           
    //        11 
    //       1331
    //      13321
    //     13321 
    //    1331   
    //    11     
    //           
    0x00, 0x00, 0x06, 0x00, 0x0F, 0x06, 0x1D, 0x0E, 0x3A, 0x1C, 0x78, 0x30, 0x60, 0x00, 0x00, 0x00,
    // Ember Depths: ember
    //      1    
    //      11   
    //     131 1 
    //    13311  
    //    132331 
    //    133231 
    //     1331  
    //      11   
    0x10, 0x00, 0x18, 0x00, 0x3A, 0x10, 0x7C, 0x30, 0x6E, 0x3C, 0x76, 0x3C, 0x3C, 0x18, 0x18, 0x00,
    // Frost Vault: ice star
    //      1    
    //    1 1 1  
    //     131   
    //   1133311 
    //     131   
    //    1 1 1  
    //      1    
    //           
    0x10, 0x00, 0x54, 0x00, 0x38, 0x10, 0xFE, 0x38, 0x38, 0x10, 0x54, 0x00, 0x10, 0x00, 0x00, 0x00,
    // Toxic Mire: spore puff
    //     11    
    //    1331   
    //    1331   
    //     11 11 
    //       1331
    //    11 1331
    //   1331 11 
    //    11     
    0x30, 0x00, 0x78, 0x30, 0x78, 0x30, 0x36, 0x00, 0x0F, 0x06, 0x6F, 0x06, 0xF6, 0x60, 0x60, 0x00,
    // Shadow Keep: dark crescent
    //     1111  
    //    1331   
    //   133     
    //   133     
    //   133     
    //    1331   
    //     1111  
    //           
    0x3C, 0x00, 0x78, 0x30, 0xE0, 0x60, 0xE0, 0x60, 0xE0, 0x60, 0x78, 0x30, 0x3C, 0x00, 0x00, 0x00,
    // Golden Temple: sun spark
    //      1    
    //     111   
    //    13331  
    //   1133311 
    //    13331  
    //     111   
    //      1    
    //           
    0x10, 0x00, 0x38, 0x00, 0x7C, 0x38, 0xFE, 0x38, 0x7C, 0x38, 0x38, 0x00, 0x10, 0x00, 0x00, 0x00,
    // Bloodmoon: blood drop
    //      1    
    //      1    
    //     131   
    //     131   
    //    13331  
    //    13231  
    //     111   
    //           
    0x10, 0x00, 0x10, 0x00, 0x38, 0x10, 0x38, 0x10, 0x7C, 0x38, 0x6C, 0x38, 0x38, 0x00, 0x00, 0x00,
    // Void Sanctum: void ring
    //           
    //     1111  
    //    1    1 
    //    1 33 1 
    //    1 33 1 
    //    1    1 
    //     1111  
    //           
    0x00, 0x00, 0x3C, 0x00, 0x42, 0x00, 0x5A, 0x18, 0x5A, 0x18, 0x42, 0x00, 0x3C, 0x00, 0x00, 0x00,
};

#if HSHOT_SHAPES
// Hero shot shapes (#508): colours 1 (rim) and 3 (core) only, as the shared
// bullet uses, so each class's palette row from #689 colours them the same.
static const u8 hshot_art[HSHOT_TILE_COUNT * 16] = {
    // Feather Shuriken (Corvin), A: a 4-point star, edge on
    //      11   
    //      11   
    //      33   
    //   11333311
    //   11333311
    //      33   
    //      11   
    //      11   
    0x18, 0x00, 0x18, 0x00, 0x18, 0x18, 0xFF, 0x3C, 0xFF, 0x3C, 0x18, 0x18, 0x18, 0x00, 0x18, 0x00,
    // Feather Shuriken, B: the star a quarter-turn on (it spins)
    //           
    //    11  11 
    //    131131 
    //     1331  
    //     1331  
    //    131131 
    //    11  11 
    //           
    0x00, 0x00, 0x66, 0x00, 0x7E, 0x24, 0x3C, 0x18, 0x3C, 0x18, 0x7E, 0x24, 0x66, 0x00, 0x00, 0x00,
    // Bubble Bolt (Picsean), A: a hollow bubble, lit top left
    //     1111  
    //    13   1 
    //   1 3    1
    //   1      1
    //   1      1
    //   1      1
    //    1    1 
    //     1111  
    0x3C, 0x00, 0x62, 0x20, 0xA1, 0x20, 0x81, 0x00, 0x81, 0x00, 0x81, 0x00, 0x42, 0x00, 0x3C, 0x00,
    // Bubble Bolt, B: the bubble squashed wide (it wobbles)
    //           
    //    111111 
    //   1 33   1
    //   1 3    1
    //   1      1
    //   1      1
    //    111111 
    //           
    0x00, 0x00, 0x7E, 0x00, 0xB1, 0x30, 0xA1, 0x20, 0x81, 0x00, 0x81, 0x00, 0x7E, 0x00, 0x00, 0x00,
};
#endif

void eshot_room_enter(u8 basilisk_art) BANKED {
#if ESHOT_SHAPES
    // A Basilisk tier (1-3) owns tiles 10-25 for this room. The Fuse
    // Hurler's blast-only load (4) uses 26-39 and leaves these alone.
    if (basilisk_art >= 1 && basilisk_art <= 3) {
        eshot_shapes_off();
        return;
    }
    VBK_REG = 1;
    set_sprite_data(ESHOT_TILE, ESHOT_TILE_COUNT, eshot_art);
#if HSHOT_SHAPES
    set_sprite_data(HSHOT_TILE, HSHOT_TILE_COUNT, hshot_art);
#endif
    VBK_REG = 0;
    eshot_tile = (u8)(ESHOT_TILE + run_state.bosses_beaten % 9u);
#else
    (void)basilisk_art;
#endif
}

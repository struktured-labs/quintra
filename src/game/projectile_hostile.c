#pragma bank 16
// Hostile motion stays in bank 16. Bank 3 is at the emergency floor once the
// miss scan and the hit handler are split, so this remains a banked call.

#include <gb/gb.h>

#include "core/types.h"
#include "game/entity.h"
#include "game/room.h"
#include "game/enemy_odd.h"
#include "render/tiles.h"
#include "render/enemy_shot_art.h"

// Tile ids at or below BGT_FLOOR3, other than the wall at 2, are not in the
// hostile solid set (pillar 21, crystal 22, crack 24, pot 32, tree 39).
// Passing over floor is the same decision as the old six-way solid test.
void projectile_update_hostile(entity_t *e, u8 idx) BANKED {
    i16 px, py;
    i16 sx, sy;
    u8 ux, uy, tx, ty, t;
    if (e->ai_data[6] == PROJ_AUX_ODD_SHOT) {
        odd_shot_update(e, idx);
        return;
    }
    // Enemy shot shapes (#508): the capsule becomes this room's shape (or
    // back, when a Basilisk has taken the tiles), and the palette's VRAM-bank
    // bit follows the tile. Shots spawn as the capsule, so a caller that
    // recolours a fresh shot cannot strand a shape in the wrong bank.
    t = e->sprite_tile;
    if (t == SPR_BULLET_B || ESHOT_IS_SHAPE_TILE(t)) {
        t = eshot_tile;
        e->sprite_tile = t;
        if (t == SPR_BULLET_B) e->palette &= (u8)~0x08u;
        else e->palette |= 0x08u;
    }
    px = (i16)(e->x + e->vx);
    py = (i16)(e->y + e->vy);
    e->x = px;
    e->y = py;
    ux = (u8)px;
    uy = (u8)py;
    // A nonzero high byte is px/py < 0 or >= 256, which also fails the
    // signed edge test. In-range pixels then compare as plain bytes.
    if (((u8)((u16)px >> 8) | (u8)((u16)py >> 8)) != 0
        || ux < 8 || ux > (u8)(room_world_width - 8)
        || uy < 8 || uy > (u8)(room_world_height - 8)) {
        entity_kill(idx);
        return;
    }
    sx = (i16)(ux + 4);
    sy = (i16)(uy + 4);
    tx = (u8)(sx >> 3);
    ty = (u8)(sy >> 3);
    t = (room_world_width == ROOM_VIEW_W_PX
            || (tx < ROOM_W && ty < ROOM_H))
        ? room_tilemap[ty][tx]
        : room_tile_at_px(sx, sy);
    if (t <= BGT_FLOOR3 && t != BGT_WALL) return;
    if (e->damage >= 2 && t == BGT_CRYSTAL) {
        room_break_crystal(tx, ty);
        fx_spawn(SPR_FX_IMPACT, 2, px, py, 8);
        entity_kill(idx);
        return;
    }
    if (e->damage >= 2 && t == BGT_POT) {
        room_break_pot(tx, ty);
        fx_spawn(SPR_FX_IMPACT, 2, px, py, 8);
        entity_kill(idx);
        return;
    }
    if (t == BGT_WALL || t == BGT_PILLAR || t == BGT_TREE || t == BGT_CRYSTAL
        || t == BGT_WALL_CRACK || t == BGT_WALL_BOMB || t == BGT_POT) {
        fx_spawn(SPR_FX_IMPACT, 2, px, py, 4);
        entity_kill(idx);
    }
}

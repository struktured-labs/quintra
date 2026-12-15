#pragma bank 16
// Hostile motion stays in bank 16. Bank 3 is at the emergency floor once the
// miss scan and the hit handler are split, so this remains a banked call.

#include <gb/gb.h>
#include <stddef.h>

#include "core/types.h"
#include "game/entity.h"
#include "game/room.h"
#include "game/enemy_odd.h"
#include "render/tiles.h"
#include "render/enemy_shot_art.h"

// Tile ids at or below BGT_FLOOR3, other than the wall at 2, are not in the
// hostile solid set (pillar 21, crystal 22, crack 24, pot 32, tree 39).
// Passing over floor is the same decision as the old six-way solid test.
// Enemy shot shapes (#508): the capsule becomes this room's shape (or
// back, when a Basilisk has taken the tiles), and the palette's VRAM-bank
// bit follows the tile. Shots spawn as the capsule, so a caller that
// recolours a fresh shot cannot strand a shape in the wrong bank.
// Its own function (#767): inline, SDCC spilled the motion and tile-probe
// temporaries below to the stack, which cost ~2% of a fractal-room frame.
static void eshot_sync(entity_t *e) {
    u8 t = e->sprite_tile;
    if (t == SPR_BULLET_B || ESHOT_IS_SHAPE_TILE(t)) {
        t = eshot_tile;
        e->sprite_tile = t;
        if (t == SPR_BULLET_B) e->palette &= (u8)~0x08u;
        else e->palette |= 0x08u;
    }
}

// x += vx, y += vy (vx, vy sign-extended: the C int add, wrapped to i16),
// in place. Returns the OR of both high bytes: nonzero is px/py < 0 or
// >= 256. In C, SDCC reloaded e from the stack for every field and spilled
// each sum, ~330 clocks a line for every hostile shot every frame (#767).
// sdcccall(1): e in DE, result in A.
typedef char hostile_step_layout[(offsetof(entity_t, x) == 3
    && offsetof(entity_t, y) == 7 && offsetof(entity_t, vx) == 10
    && offsetof(entity_t, vy) == 11 && sizeof(ppos_t) == 2) ? 1 : -1];
static u8 hostile_step(entity_t *e) __naked {
    e;
    __asm
        ld  hl, #10
        add hl, de
        ld  a, (hl+)        ; vx
        ld  c, a
        ld  b, (hl)         ; vy
        ld  h, d
        ld  l, e
        inc hl
        inc hl
        inc hl              ; x
        ld  a, c
        rlca
        sbc a, a
        ld  e, a            ; vx sign
        ld  a, (hl)
        add a, c
        ld  (hl+), a
        ld  a, (hl)
        adc a, e
        ld  (hl), a
        ld  d, a            ; x high byte
        inc hl
        inc hl
        inc hl              ; y
        ld  a, b
        rlca
        sbc a, a
        ld  e, a            ; vy sign
        ld  a, (hl)
        add a, b
        ld  (hl+), a
        ld  a, (hl)
        adc a, e
        ld  (hl), a
        or  a, d
        ret
    __endasm;
}

void projectile_update_hostile(entity_t *e, u8 idx) BANKED {
    u8 ux, uy, tx, ty, t;
    if (e->ai_data[6] == PROJ_AUX_ODD_SHOT) {
        odd_shot_update(e, idx);
        return;
    }
    // The Hex Walker wave (tile SPR_FX_BEAM_HEAD) passes through: eshot_sync
    // only retiles capsule and shape tiles. Its trail comes from the
    // walker's own tick, so ordinary shots pay nothing here (#1313).
    eshot_sync(e);
    // A nonzero high byte is x/y < 0 or >= 256, which also fails the
    // signed edge test. In-range pixels then compare as plain bytes.
    t = hostile_step(e);
    ux = (u8)e->x;
    uy = (u8)e->y;
    if (t
        || ux < 8 || ux > (u8)(room_world_width - 8)
        || uy < 8 || uy > (u8)(room_world_height - 8)) {
        entity_kill(idx);
        return;
    }
    // The edge test leaves ux, uy <= 247, so the probe point fits a byte.
    ux += 4;
    uy += 4;
    tx = (u8)(ux >> 3);
    ty = (u8)(uy >> 3);
    t = (room_world_width == ROOM_VIEW_W_PX
            || (tx < ROOM_W && ty < ROOM_H))
        ? room_tilemap[ty][tx]
        : room_tile_at_px((i16)ux, (i16)uy);
    if (t <= BGT_FLOOR3 && t != BGT_WALL) return;
    if (e->damage >= 2 && t == BGT_CRYSTAL) {
        room_break_crystal(tx, ty);
        fx_spawn(SPR_FX_IMPACT, 2, e->x, e->y, 8);
        entity_kill(idx);
        return;
    }
    if (e->damage >= 2 && t == BGT_POT) {
        room_break_pot(tx, ty);
        fx_spawn(SPR_FX_IMPACT, 2, e->x, e->y, 8);
        entity_kill(idx);
        return;
    }
    if (t == BGT_WALL || t == BGT_PILLAR || t == BGT_TREE || t == BGT_CRYSTAL
        || t == BGT_WALL_CRACK || t == BGT_WALL_BOMB || t == BGT_POT) {
        fx_spawn(SPR_FX_IMPACT, 2, e->x, e->y, 4);
        entity_kill(idx);
    }
}

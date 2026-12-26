#pragma bank 9

#include <gb/gb.h>

#include "core/types.h"
#include "game/enemy_ai.h"
#include "game/briar_crown.h"
#include "game/boss_flash.h"
#include "game/entity.h"
#include "game/room.h"

extern u8 entity_anim_counter;

// A broad cobra head, not the generic square 4x4 Colossus frame: three rows of
// four sprites, straight into shadow OAM 4..15 (#1726), tiles in order. #1843:
// SM83, as SDCC's loop over an OAM_item_t took 7,000 clocks for these 48 bytes.
// x in A, y in E, tile and prop on the stack, which the callee clears.
static void hood(u8 x, u8 y, u8 tile, u8 prop) __naked {
    (void)x; (void)y; (void)tile; (void)prop;
    __asm
        ld  d, a                ; x
        ldhl sp, #2
        ld  a, (hl+)
        ld  c, a                ; tile
        ld  b, (hl)             ; prop
        ld  hl, #(_shadow_OAM + 16)
        ld  a, #3
    90101$:
        push af
        ld  a, #4
    90102$:
        push af
        ld  a, e
        ld  (hl+), a
        ld  a, d
        ld  (hl+), a
        add a, #8
        ld  d, a
        ld  a, c
        ld  (hl+), a
        inc c
        ld  a, b
        ld  (hl+), a
        pop af
        dec a
        jr  nz, 90102$
        ld  a, d
        sub a, #32
        ld  d, a
        ld  a, e
        add a, #8
        ld  e, a
        pop af
        dec a
        jr  nz, 90101$
        pop hl
        add sp, #2
        jp  (hl)
    __endasm;
}

void serpent_draw(void) BANKED {
    entity_t *e;
    u8 oam = 4;
    u8 pal, flash, head_pal, tile;
    i16 sx, sy;
    if (!serpent_tail_active || serpent_head_index >= MAX_ENTITIES) return;
    serpent_body_draw();
    e = &entities[serpent_head_index];
    if (!serpent_tail_active || !(e->flags & EF_ACTIVE) || !(e->flags & EF_ON_SCREEN)) {
        while (oam < 16) move_sprite(oam++, 0, 0);
        return;
    }
    pal = e->palette;
    flash = e->ai_data[7] ? 1 : 0;
    if (flash) e->ai_data[7]--;
    // The tells and feeding tint the hood (a hit is boss_flash.c's, #1738) instead of parking all twelve
    // sprites at (0,0). The former disappearance was real cartridge flicker;
    // the shot palette gives a readable gold pulse instead (#1726: slot 0 is
    // the skeletons' bone, whose accent drew the crown pink).
    head_pal = (flash && (e->ai_data[7] & 1) && !boss_flash_t) ? 2 : pal;
    sx = FIX8_TO_INT(e->x) - room_camera_x + 8;
    sy = FIX8_TO_INT(e->y) - room_camera_y + 16;
    // #1467: the crown shows its bloom (the open heart) exactly while it
    // can be hurt. Twelve sprites, same places; bank-1 128..139.
    tile = e->sprite_tile;
    if (br_bloom) {
        tile = 128;
        head_pal |= 0x08;
    }

    hood((u8)sx, (u8)sy, tile, head_pal);
}

#pragma bank 9

#include <gb/gb.h>

#include "core/types.h"
#include "game/enemy_ai.h"
#include "game/briar_crown.h"
#include "game/boss_flash.h"
#include "game/entity.h"
#include "game/room.h"

extern u8 entity_anim_counter;

void serpent_draw(void) BANKED {
    entity_t *e;
    u8 oam = 4;
    u8 r, c, x, y, pal, flash, head_pal, tile;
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

    // A broad cobra head, not the generic square 4x4 Colossus frame. Straight
    // into shadow OAM (#1726): 36 sprite-API calls a frame were 5% of it.
    {
        OAM_item_t *it = &shadow_OAM[4];
        r = 3;
        y = (u8)sy;
        do {
            x = (u8)sx;
            c = 4;
            do {
                it->y = y;
                it->x = x;
                it->tile = tile++;
                it->prop = head_pal;
                ++it;
                x += 8;
            } while (--c);
            y += 8;
        } while (--r);
    }
}

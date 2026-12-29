#pragma bank 6

#include <gb/gb.h>

#include "core/types.h"
#include "game/entity.h"
#include "game/boss_bar.h"
#include "game/oam_cap.h"
#include "game/entity_draw_run.h"
extern u8 new_monsters_in_room;
extern u8 confusion_swirl_live;
void new_monsters_draw(void) BANKED;
#include "game/dungeon_director.h"
#include "game/enemy_ai.h"
#include "game/cinder_big.h"
#include "game/player.h"
#include "game/pickup.h"
#include "game/powerup.h"
#include "game/projectile.h"
#include "game/boss_projectile.h"
#include "game/room.h"
#include "game/status.h"
#include "game/blind_hide.h"
#include "render/tiles.h"
#include "render/large_boss.h"
#include "game/hexa_boss.h"
#include "game/hexa_fall.h"
#include "content.h"
#include "game/entity_draw_cells.h"

void facet_ram_draw(entity_t *e, u8 oam, u8 bx, u8 by, u8 pal) BANKED;

extern u8 entity_anim_counter;
extern u8 entity_oam_high;
u8 entity_oam_cap = 40;
u8 entity_shot_cap = 40;
u8 entity_enemy_cells;
u8 entity_oam_top = 40;

static u8 enemy_is_big16(const entity_t *e) {
    u8 eid = e->ai_data[0];
    if (e->type == ENT_PICKUP)
        return e->sprite_tile >= SPR_TOWN_RESIDENT_BIG
            && e->sprite_tile < SPR_BIG_ACTOR_END;
    if (e->type != ENT_ENEMY) return 0;
    {
        /* 35..41: the specialists (#502) keep 6x6 hitboxes and draw centred
           on them (2); Vault Hand 37 and Bane Brute 38 (13x13 hitboxes) draw
           from the body's corner (1); the Ley Basilisk's blank core 40 is
           8x8 (0). */
        static const u8 big_rel[7] = { 2, 2, 1, 1, 2, 0, 2 };
        u8 rel = (u8)(eid - ENEMY_VEIL_MAGUS);
        if (rel < 7) return big_rel[rel];
    }
    if (eid == ENEMY_STONE_SENTINEL) return 1;
    return (eid == ENEMY_ORC || eid == ENEMY_BOMBER || eid == ENEMY_WARLOCK
        || eid == ENEMY_CINDER_MAW || eid == ENEMY_FACET_RAM
        || eid == ENEMY_STAGE_REAPER
        /* Lane-13 odd bodies (enemy_odd.c), bank-1 tiles. */
        || eid >= ENEMY_CINDER_HOPPER);
}


static u8 world_camera_step(u8 current, i16 player_pos,
                            u8 world_extent, u8 view_extent) {
    u8 anchor = (u8)((view_extent - 16) >> 1);
    u8 desired = (player_pos > anchor) ? (u8)(player_pos - anchor) : 0;
    u8 max_camera = (u8)(world_extent - view_extent);
    if (desired > max_camera) desired = max_camera;
    if (current < desired) {
        current = (u8)(current + 2);
        if (current > desired) current = desired;
    } else if (current > desired) {
        current = (current >= 2) ? (u8)(current - 2) : 0;
        if (current < desired) current = desired;
    }
    return current;
}

void entity_draw_all_world(void) BANKED {
    u8 i;
    u8 oam = serpent_tail_active ? 16 : cinder_pack_active ? cinder_oam_end : 4;
    room_camera_x = (room_world_width > ROOM_VIEW_W_PX)
        ? world_camera_step(room_camera_x, player.x,
            room_world_width, ROOM_VIEW_W_PX) : 0;
    room_camera_y = (room_world_height > ROOM_VIEW_H_PX)
        ? world_camera_step(room_camera_y, player.y,
            room_world_height, ROOM_VIEW_H_PX) : 0;
    // Plain sprites go through the same register-only scan as the compact
    // renderer (bank 30). The camera step above has already moved
    // room_camera_x/y, which is all the scan reads; the C leaf cost ~2.7k
    // clocks a sprite and this path runs every frame the camera follows.
#define ENTITY_DRAW_RUN
#define ENTITY_DRAW_SX(e) \
    ((u8)(FIX8_TO_INT((e)->x) - room_camera_x + 8))
#define ENTITY_DRAW_SY(e) \
    ((u8)(FIX8_TO_INT((e)->y) - room_camera_y + 16))
#include "game/entity_draw_core.h"
#undef ENTITY_DRAW_RUN
#undef ENTITY_DRAW_SX
#undef ENTITY_DRAW_SY
    if (new_monsters_in_room || player_status_kind == QSTATUS_CONFUSION
        || confusion_swirl_live)
        new_monsters_draw();
}

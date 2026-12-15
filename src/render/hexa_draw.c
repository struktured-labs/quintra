#pragma bank 15
// Limb quads. Split from the tick bank so the draw can use plain sprite
// calls without crowding the encounter bank.
//
// #1301 step 4: in a sanctum larger than the view the quads are world-space:
// each is placed with the arena camera subtracted, culled at the view's
// edge, followed by the threat cues, and the rest of OAM 4..23 is parked.
// The one-screen sanctum keeps the original draw and its cost.

#include <gb/gb.h>

#include "game/boss_arena.h"
#include "game/entity.h"
#include "game/hexa_boss.h"
#include "game/room.h"

extern i8 hexa_limb_ox[5];
extern i8 hexa_limb_oy[5];
extern u8 hexa_limb_flash[5];

u8 hexa_draw_stamp;

static const u8 limb_x[5] = { 32, 112, 24, 120, 72 };
static const u8 limb_y[5] = { 72, 72, 32, 32, 16 };

#define HEXA_OAM_END 24   // limb quads own OAM 4..23 (entity_draw_core.h)

// A quad straddling the view's edge, cell by cell (a scrolled sanctum only).
static u8 draw_cells(u8 oam, i16 sx, i16 sy, u8 base, u8 pal) {
    u8 c;
    for (c = 0; c < 4; ++c) {
        i16 cx = sx + ((c & 1) ? 8 : 0);
        i16 cy = sy + ((c & 2) ? 8 : 0);
        // OAM x 1..167, y 9..151: on the playfield, never over the HUD.
        if (cx <= 0 || cx >= 168 || cy <= 8 || cy >= 152) continue;
        move_sprite(oam, (u8)cx, (u8)cy);
        set_sprite_tile(oam, (u8)(base + c));
        set_sprite_prop(oam, pal);
        ++oam;
    }
    return oam;
}

// A scrolled sanctum (#1300's): world-space quads, culled cell by cell at
// the view's edge, then the threat cues, then the rest of 4..23 parked.
static u8 draw_world(u8 oam) {
    u8 i;
    u8 cam_x = room_camera_x, cam_y = room_camera_y;
    for (i = 0; i < 5; ++i) {
        u8 pose = (hexa_limb_state[i] == HEXA_LIMB_TELEGRAPH
                   || hexa_limb_state[i] == HEXA_LIMB_ACTIVE) ? 4 : 0;
        u8 base = (u8)(HEXA_LIMB_TILE + (i * 8) + pose);
        u8 pal = (hexa_spotlight_limb == i) ? 6 : 5;
        i16 wx = (i16)limb_x[i] + hexa_limb_ox[i] + 8;
        i16 wy = (i16)limb_y[i] + hexa_limb_oy[i] + 16;
        u8 sx, sy, s0;
        if (hexa_limb_state[i] == HEXA_LIMB_BROKEN) wy += 4;
        if (hexa_limb_flash[i] && (hexa_limb_flash[i] & 1) == 0)
            pal = (hexa_limb_state[i] == HEXA_LIMB_TELEGRAPH) ? 7 : 0;
        pal |= 0x08;
        wx -= cam_x;
        wy -= cam_y;
        if (wx <= 0 || wx >= 160 || wy <= 8 || wy >= 144) {
            oam = draw_cells(oam, wx, wy, base, pal);
            continue;
        }
        // The whole quad is in view (always, in the one-screen sanctum):
        // the original four-cell write.
        sx = (u8)wx;
        sy = (u8)wy;
        s0 = oam;
        move_sprite(s0, sx, sy);
        move_sprite((u8)(s0 + 1), (u8)(sx + 8), sy);
        move_sprite((u8)(s0 + 2), sx, (u8)(sy + 8));
        move_sprite((u8)(s0 + 3), (u8)(sx + 8), (u8)(sy + 8));
        set_sprite_tile(s0, base);
        set_sprite_tile((u8)(s0 + 1), (u8)(base + 1));
        set_sprite_tile((u8)(s0 + 2), (u8)(base + 2));
        set_sprite_tile((u8)(s0 + 3), (u8)(base + 3));
        set_sprite_prop(s0, pal);
        set_sprite_prop((u8)(s0 + 1), pal);
        set_sprite_prop((u8)(s0 + 2), pal);
        set_sprite_prop((u8)(s0 + 3), pal);
        oam = (u8)(s0 + 4);
    }
    if (ARENA_CUE(0)[2] | ARENA_CUE(1)[2])
        oam = boss_arena_cue_draw(oam, HEXA_OAM_END);
    while (oam < HEXA_OAM_END) move_sprite(oam++, 0, 0);
    return oam;
}

u8 hexa_boss_draw(u8 oam) BANKED {
    u8 i;
    if (!hexa_boss_active) return oam;
    if (hexa_core_entity >= MAX_ENTITIES
        || !(entities[hexa_core_entity].flags & EF_ACTIVE)) {
        hexa_boss_active = 0;
        boss_arena_body_end();
        boss_arena_end();
        return oam;
    }
    if (room_world_width > ROOM_VIEW_W_PX || room_world_height > ROOM_VIEW_H_PX) {
        oam = draw_world(oam);
        hexa_draw_stamp++;
        return oam;
    }
    // The one-screen sanctum (today's): every quad is in view at camera 0,
    // so this is the original draw, inline, at its measured cost
    // (test_hexa_dragmar's frame budget).
    for (i = 0; i < 5; ++i) {
        u8 pose = (hexa_limb_state[i] == HEXA_LIMB_TELEGRAPH
                   || hexa_limb_state[i] == HEXA_LIMB_ACTIVE) ? 4 : 0;
        u8 base = (u8)(HEXA_LIMB_TILE + (i * 8) + pose);
        u8 pal = (hexa_spotlight_limb == i) ? 6 : 5;
        u8 sx = (u8)((i16)limb_x[i] + hexa_limb_ox[i] + 8);
        u8 sy = (u8)((i16)limb_y[i] + hexa_limb_oy[i] + 16);
        u8 s0;
        if (hexa_limb_state[i] == HEXA_LIMB_BROKEN) sy = (u8)(sy + 4);
        if (hexa_limb_flash[i] && (hexa_limb_flash[i] & 1) == 0)
            pal = (hexa_limb_state[i] == HEXA_LIMB_TELEGRAPH) ? 7 : 0;
        pal |= 0x08;
        s0 = oam;
        move_sprite(s0, sx, sy);
        move_sprite((u8)(s0 + 1), (u8)(sx + 8), sy);
        move_sprite((u8)(s0 + 2), sx, (u8)(sy + 8));
        move_sprite((u8)(s0 + 3), (u8)(sx + 8), (u8)(sy + 8));
        set_sprite_tile(s0, base);
        set_sprite_tile((u8)(s0 + 1), (u8)(base + 1));
        set_sprite_tile((u8)(s0 + 2), (u8)(base + 2));
        set_sprite_tile((u8)(s0 + 3), (u8)(base + 3));
        set_sprite_prop(s0, pal);
        set_sprite_prop((u8)(s0 + 1), pal);
        set_sprite_prop((u8)(s0 + 2), pal);
        set_sprite_prop((u8)(s0 + 3), pal);
        oam = (u8)(s0 + 4);
    }
    hexa_draw_stamp++;
    return oam;
}

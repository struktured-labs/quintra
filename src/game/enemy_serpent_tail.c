#pragma bank 8

#include "game/briar_crown.h"
#include "game/briar_snake.h"
#include <gb/gb.h>

#include "audio/sfx.h"
#include "core/types.h"
#include "game/fight_relief.h"
#include "game/enemy_ai.h"
#include "game/player.h"
#include "game/room.h"
#include "render/hud.h"

// #1499: in boss_overlay (boss_overlay.h), shared with the other Colossi's tables.
extern u8 serpent_tail_x[SERPENT_TAIL_POINTS];
extern u8 serpent_tail_y[SERPENT_TAIL_POINTS];
u8 serpent_tail_count;
u8 serpent_tail_visible;
u8 serpent_tail_active;
u8 serpent_head_index;

void serpent_tail_update(entity_t *e) BANKED {
    u8 i, c, n;
    u8 *trail;
    u8 cx = (u8)(FIX8_TO_INT(e->x) + 12);
    u8 cy = (u8)(FIX8_TO_INT(e->y) + 12);
    u8 dx = (cx > serpent_tail_x[0])
        ? (u8)(cx - serpent_tail_x[0]) : (u8)(serpent_tail_x[0] - cx);
    u8 dy = (cy > serpent_tail_y[0])
        ? (u8)(cy - serpent_tail_y[0]) : (u8)(serpent_tail_y[0] - cy);

    // It grows only by eating (briar_snake.c, #1726).
    if ((u16)(dx + dy) >= 8) {
        // A leg's points sit exactly 8 px apart, one to a cell (#1726): at 2
        // or 3 px a tick the crown overshoots, and the overshoot skipped
        // cells, a hole in what is now a wall. The rest waits for the next.
        if (dx > 8) cx = cx > serpent_tail_x[0] ? (u8)(serpent_tail_x[0] + 8)
                                                : (u8)(serpent_tail_x[0] - 8);
        if (dy > 8) cy = cy > serpent_tail_y[0] ? (u8)(serpent_tail_y[0] + 8)
                                                : (u8)(serpent_tail_y[0] - 8);
        // Head first: carry each value back one place (#1726: one read and
        // one write a segment, where the copy from the tip took two walks).
        trail = serpent_tail_x;
        c = *trail;
        i = SERPENT_TAIL_MAX;
        do { ++trail; n = *trail; *trail = c; c = n; } while (--i);
        trail = serpent_tail_y;
        c = *trail;
        i = SERPENT_TAIL_MAX;
        do { ++trail; n = *trail; *trail = c; c = n; } while (--i);
        serpent_tail_x[0] = cx;
        serpent_tail_y[0] = cy;
        serpent_body_dirty = 1;
    }
    serpent_tail_shield_tick(e);
}

void serpent_tail_contact(void) BANKED {
    u8 i, count, cx, cy, dx, dy, tx, ty;
    u8 *xs = serpent_tail_x + 1, *ys = serpent_tail_y + 1;
    if (!serpent_tail_active) return;
    if (player.iframes || player.shield_timer) return;
    if (serpent_head_index >= MAX_ENTITIES
        || entities[serpent_head_index].type != ENT_ENEMY
        || !(entities[serpent_head_index].flags & EF_ACTIVE)) return;
    cx = (u8)(player.x + 8);
    cy = (u8)(player.y + 12);
    count = serpent_tail_visible;
    if (count >= serpent_tail_count) count = serpent_tail_count - 1;
    // #1467: withered segments are dry twigs and never lash.
    if (count >= br_wither) count = (u8)(br_wither - 1);
    // The stretched neck (#1726) is a gap: neither wall nor lash.
    if (count <= br_stretch) return;
    count = (u8)(count - br_stretch);
    xs += br_stretch;
    ys += br_stretch;
    for (i = count; i; --i, ++xs, ++ys) {
        tx = (*xs & 0xF8) + 4;
        dx = (u8)(cx - tx + 7);
        if (dx >= 15) continue;
        ty = (*ys & 0xF8) + 4;
        dy = (u8)(cy - ty + 7);
        if (dy < 15) {
            u8 lash = fight_colossus_soak(1);   // #661: Normal stages 1-3
            player.hp = (player.hp > lash) ? (u8)(player.hp - lash) : 0;
            player.iframes = 24;
            if (fight_hurt_feedback(lash, SFX_HURT))   // #1645: 0 is a block
                room_shake(1, 10);
            return;
        }
    }
}

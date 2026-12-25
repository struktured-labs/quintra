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
#include "game/run_state.h"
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

// #1751: a touch always costs a half-heart and throws the hero clear. The
// stage's soak (27%, Corvin 13%) turned most lashes into blocks, each block
// still gave 24 i-frames and nothing moved the hero: 21 lashes in ten
// seconds on the body cost two to five half-hearts, and it shielded them
// from everything else.
// 60 i-frames, not 40: at 40 one mistake was two lashes (balance_arena:
// skilled 0 wins of 40, against 7 of 25 at 60 with the crown's own touch
// left under the soak; main 15 of 40).
#define LASH_IFRAMES      60
#define LASH_IFRAMES_EASY 120

void serpent_tail_contact(void) BANKED {
    u8 i, seg, lo, span, dy;
    const u8 *xs;
    if (!serpent_tail_active) return;
    if (player.iframes || player.shield_timer) return;
    if (serpent_head_index >= MAX_ENTITIES
        || entities[serpent_head_index].type != ENT_ENEMY
        || !(entities[serpent_head_index].flags & EF_ACTIVE)) return;
    i = serpent_tail_visible;
    if (i >= serpent_tail_count) i = serpent_tail_count - 1;
    // #1467: withered segments are dry twigs and never lash.
    if (i >= br_wither) i = (u8)(br_wither - 1);
    // The stretched neck (#1726) is a gap: neither wall nor lash.
    if (i <= br_stretch) return;
    // A segment lashes when its cell's middle is within 7 px of the hero's
    // feet point (x + 8, y + 12) on both axes. Cells are 8 px apart, so only
    // one or two columns can be: one subtract and one compare a segment
    // instead of a mask and a distance, on every tick without i-frames
    // (#1726: this room is at its frame floor).
    lo = (u8)(player.x + 4) & 0xF8;             // the first such column
    span = (u8)(lo + 8) <= (u8)(player.x + 11) ? 16 : 8;
    xs = serpent_tail_x + br_stretch + 1;
    i = (u8)(i - br_stretch);
    do {
        if ((u8)(*xs++ - lo) >= span) continue;
        seg = (u8)(xs - serpent_tail_x - 1);
        // y + 12, less the cell's middle (its top + 4), plus 7. In two steps:
        // as one expression SDCC 4.5.1 folded the constants and added the
        // row it should subtract, and the hedge never lashed.
        dy = (u8)(player.y + 15);
        dy = (u8)(dy - (u8)(serpent_tail_y[seg] & 0xF8));
        if (dy >= 15) continue;
        if (player.hp) player.hp--;
        player.iframes = RUN_IS_EASY() ? LASH_IFRAMES_EASY : LASH_IFRAMES;
        fight_hurt_feedback(1, SFX_HURT);
        room_shake(1, 10);
        briar_fling(seg);
        return;
    } while (--i);
}

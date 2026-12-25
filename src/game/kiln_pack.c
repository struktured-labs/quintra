#pragma bank 15   /* pinned by bank-map.txt: 52 (kiln.c) is full */
// The Kilnback pack's wall and pincer drills (the pincer's marks: kiln_shot.c). See kiln_pack.h and
// docs/superpowers/specs/2026-12-24-kilnback-drills.md.
#include <gb/gb.h>

#include "audio/sfx.h"
#include "core/types.h"
#include "game/enemy_ai.h"
#include "game/kiln_pack.h"
#include "game/player.h"
#include "game/run_state.h"

u8 kp_tell;
u8 kp_gx[CINDER_KILNBACKS], kp_gy[CINDER_KILNBACKS];
u8 kp_flip;                      // the wall comes from the right; the
                                 // pincer's bit i: Kilnback i is on the right
u8 kp_x;                         // where the pincer closes

// KP_WALL: a file on the side with more room, sealed but for one gap 28 px
// tall, whose centre is 21 px from the hero's feet: he starts 7 px outside.
// Bodies stand 14 px apart, their contact height, so the line has no slit.
static void wall_form(u8 px, u8 py) {
    u8 i, up, down;
    u8 side = py < 56;                           // the gap is below the hero
    kp_flip = px < 104;
    if (kp_flip) px += 72;
    else px -= 72;
    down = (u8)(py + 1);
    if (side) down += 42;
    up = down < 42 ? 0 : (u8)(down - 42);
    for (i = 0; i < cinder_pack_alive; ++i) {
        kp_gx[i] = px;
        // The hero's side fills first, then the two sides in turn.
        if ((((i & 1) ^ side) && (up >= KP_TOP || !i)) || down > KP_BOTTOM) {
            kp_gy[i] = up < KP_TOP ? KP_TOP : up;
            up = up < 30 ? 0 : (u8)(up - 14);
        } else {
            kp_gy[i] = down;
            down += 14;
        }
    }
}

void kiln_pack_drill(void) BANKED {
    u8 go = RUN_IS_EASY() ? 76 : 64;             // the charge starts
    u8 t = cinder_timer;
    u8 i;
    if (t < 20) {
        if (cinder_pattern == KP_WALL) wall_form((u8)player.x, (u8)player.y);
        else kiln_pincer_form((u8)player.x, (u8)player.y);
    } else if (t >= 36 && t < go) {
        kp_tell = 0x1F;
        if (!(t & 7)) sfx_play(SFX_TICK);
    } else if (t == go) {
        // The pincer's jaws overlap: no slit where the hero stood.
        for (i = 0; i < cinder_pack_alive; ++i) {
            if (cinder_pattern == KP_WALL) kp_gx[i] = kp_flip ? KP_LEFT : KP_RIGHT;
            else if (kp_gx[i] > kp_x) kp_gx[i] = (u8)(kp_x + 4);
            else kp_gx[i] = (u8)(kp_x - 4);
        }
    }
}

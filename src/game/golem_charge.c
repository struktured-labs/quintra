#pragma bank 20   /* pinned: golem_fuse.c's bank has no room */
// The giant fist's charge into the wall (#1742), from golem_fuse.c.
#include <gb/gb.h>

#include "audio/boss_voice.h"
#include "audio/sfx.h"
#include "core/types.h"
#include "game/boss_touch.h"
#include "game/entity.h"
#include "game/golem_fuse.h"
#include "game/golem_huge.h"
#include "game/player.h"
#include "game/room.h"
#include "game/run_state.h"
#include "game/sun_golem.h"
#include "render/tiles.h"

#define EASY RUN_IS_EASY()
#define S(i)  (sun_state[i])
#define WALL_L   8
#define WALL_R   ((u8)(room_world_width - 8 - SG_GIANT))

static u8 toward(u8 v, u8 target, u8 s) {
    if (v < target) return (u8)(target - v <= s ? target : v + s);
    if (v > target) return (u8)(v - target <= s ? target : v - s);
    return v;
}

static void burst(void) {
    i16 x = S(SS_FUSE_X), y = S(SS_FUSE_Y);
    fx_spawn(SPR_FX_IMPACT, 3, x + 4, y + 4, 16);
    fx_spawn(SPR_FX_IMPACT, 3, x + 20, y + 20, 16);
}

static u8 giant_touches(void) {
    i16 x = S(SS_FUSE_X), y = S(SS_FUSE_Y);
    return player.x + 13 > x + 2 && player.x + 3 < x + 30
        && player.y + 15 > y + 4 && player.y + 9 < y + 30;
}

void golem_fuse_charge(void) BANKED {
    u8 left = S(SS_FUSE_DIR), end = left ? WALL_L : WALL_R;
    if (S(SS_FUSE_V) < SG_FUSE_SPEED && (S(SS_FUSE_T)++ & 1)) S(SS_FUSE_V)++;
    S(SS_FUSE_X) = toward(S(SS_FUSE_X), end, S(SS_FUSE_V));
    if (!S(SS_FUSE_HELD) && !player.iframes && giant_touches()) {
        if (player.shield_timer) {
            player.shield_timer = 0;     // a ward breaks on it and lets it by
            player.iframes = 45;
            sfx_play(SFX_WEAK);
        } else {
            S(SS_FUSE_HELD) = 1;
            sfx_play(SFX_HURT);
            room_shake(1, 6);
        }
    }
    if (S(SS_FUSE_HELD)) {
        // Carried ahead of the knuckles, whatever the pad says, and over the
        // temple pillars (#1741) like the fist: both walls are clear of them.
        i16 x = left ? (i16)S(SS_FUSE_X) - 12 : (i16)S(SS_FUSE_X) + 28;
        if (x < 8) x = 8;
        if (x > (i16)room_world_width - 24) x = (i16)room_world_width - 24;
        player.x = (ppos_t)x;
    }
    if (S(SS_FUSE_X) != end) return;
    sg_fuse = FU_STUCK;
    sg_open = S(SS_FUSE_T) = EASY ? SG_FUSE_STUCK + 30 : SG_FUSE_STUCK;
    burst();
    if (S(SS_FUSE_HELD)) {               // worse than any touch (#1828)
        S(SS_FUSE_HELD) = 0;
        // Nothing raised while carried helps: the ward's turn was the catch.
        player.iframes = player.shield_timer = 0;
        boss_touch_hurt(TOUCH_STRIKE);
        if (player.iframes < 75) player.iframes = 75;   // out of the corner
    }
    room_shake(3, 24);
    sfx_play(SFX_DEATH);
    boss_voice(GOLEM_SKIN, BOSS_VOICE_PAIN);
}

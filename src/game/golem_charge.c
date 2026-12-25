#pragma bank 60   /* pinned: golem_fuse.c's bank has no room */
// The giant fist's charge into the wall (#1742), from golem_fuse.c.
#include <gb/gb.h>

#include "audio/boss_voice.h"
#include "audio/sfx.h"
#include "core/types.h"
#include "game/entity.h"
#include "game/fight_relief.h"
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
    room_shake(3, 24);
    sfx_play(SFX_DEATH);
    boss_voice(GOLEM_SKIN, BOSS_VOICE_PAIN);
    if (S(SS_FUSE_HELD)) {
        u8 d = fight_colossus_soak(EASY ? 1 : SG_FUSE_DMG);
        S(SS_FUSE_HELD) = 0;
        player.hp = player.hp > d ? (u8)(player.hp - d) : 0;
        player.iframes = 75;             // out of the corner, past the fist
        fight_hurt_feedback(d, SFX_HURT);
    }
}

// ------------------------------------------------------------ the fists

static u8 *fist_at(u8 i) {
    u8 *f = i < 2 ? SCRATCH_GOLEM : sun_state + SS_FIST2;
    return (i & 1) ? f + GH_FIST_BYTES : f;
}

// Two of golem_fists.c's, here for the room.
u8 golem_fists_rest(void) BANKED {
    u8 k;
    for (k = 0; k < sg_fists; ++k)
        if ((fist_at(k)[GH_FS] & 0x7F) != GH_REST) return 0;
    return 1;
}

void golem_fists_tremble(u8 low) BANKED {
    u8 k;
    for (k = 0; k < sg_fists; ++k)
        fist_at(k)[GH_FH] = (u8)((k < 2 ? SG_FIST_RISE : SG_FIST_RISE_2) - low);
}
